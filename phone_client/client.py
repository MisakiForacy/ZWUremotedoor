"""
WebSocket client for phone -> PC server communication.
Handles connection, authentication, send/receive, and reconnection.
"""
import json
import logging
import time
import threading
from typing import Optional, Callable

import websocket  # websocket-client library

logger = logging.getLogger(__name__)


class DoorClient:
    """WebSocket client that connects to the PC door server."""

    def __init__(
        self,
        server_host: str,
        server_port: int,
        auth_key: str,
        on_message: Optional[Callable] = None,
        max_retries: int = 5,
        base_delay: float = 1.0,
    ):
        self.server_url = f"ws://{server_host}:{server_port}/ws"
        self.auth_key = auth_key
        self.max_retries = max_retries
        self.base_delay = base_delay

        self._ws: Optional[websocket.WebSocketApp] = None
        self._thread: Optional[threading.Thread] = None
        self._connected = False
        self._last_message: Optional[dict] = None
        self._message_received = threading.Event()
        self._on_message_callback = on_message
        self._running = False

    @property
    def is_connected(self) -> bool:
        return self._connected

    def connect(self) -> bool:
        """Establish WebSocket connection with authentication.
        Blocks until connected or all retries exhausted.
        """
        self._running = True

        for attempt in range(self.max_retries):
            try:
                logger.info(
                    "Connecting to %s (attempt %d/%d)...",
                    self.server_url,
                    attempt + 1,
                    self.max_retries,
                )

                self._ws = websocket.WebSocketApp(
                    self.server_url,
                    on_open=self._on_open,
                    on_message=self._on_message,
                    on_error=self._on_error,
                    on_close=self._on_close,
                )

                self._thread = threading.Thread(target=self._ws.run_forever, daemon=True)
                self._thread.start()

                # Wait for auth/connection
                time.sleep(2)

                if self._connected:
                    logger.info("Connected to server!")
                    return True

            except Exception as e:
                logger.error("Connection error: %s", e)

            if attempt < self.max_retries - 1:
                delay = self.base_delay * (2 ** attempt)
                logger.info("Retrying in %.0fs...", delay)
                time.sleep(delay)

        logger.error("Failed to connect after %d attempts", self.max_retries)
        return False

    def _on_open(self, ws):
        """Called when WebSocket connection opens. Send auth."""
        logger.debug("WebSocket opened, sending auth...")
        auth_msg = json.dumps({"auth_key": self.auth_key})
        ws.send(auth_msg)

    def _on_message(self, ws, message):
        """Called when a message is received."""
        try:
            data = json.loads(message)
            msg_type = data.get("type", "unknown")
            logger.debug(
                "Received: type=%s, success=%s",
                msg_type,
                data.get("success", "?"),
            )

            # Handle auth response
            if msg_type == "connected":
                self._connected = True
                logger.info(
                    "Authenticated! Server v%s, %d registered faces.",
                    data.get("data", {}).get("server_version", "?"),
                    data.get("data", {}).get("registered_faces", 0),
                )

            # Call user callback
            if self._on_message_callback:
                self._on_message_callback(data)

            # Signal any waiters
            self._last_message = data
            self._message_received.set()

        except json.JSONDecodeError:
            logger.warning("Received non-JSON message: %s", message[:100])

    def _on_error(self, ws, error):
        logger.error("WebSocket error: %s", error)

    def _on_close(self, ws, close_status_code, close_msg):
        self._connected = False
        logger.info(
            "WebSocket closed (code=%s, msg=%s)",
            close_status_code,
            close_msg,
        )

    def send_message(self, msg_type: str, payload: dict | None = None) -> bool:
        """Send a JSON message to the server.

        Returns True if sent successfully.
        """
        if not self._ws or not self._connected:
            logger.error("Not connected. Cannot send message.")
            return False

        message = {
            "type": msg_type,
            "payload": payload or {},
        }

        try:
            self._ws.send(json.dumps(message))
            logger.debug("Sent: type=%s", msg_type)
            return True
        except Exception as e:
            logger.error("Failed to send message: %s", e)
            self._connected = False
            return False

    def wait_for_message(self, timeout: float = 30) -> Optional[dict]:
        """Wait for the next server message.

        Returns the message dict, or None on timeout.
        """
        self._message_received.clear()
        if self._message_received.wait(timeout):
            return self._last_message
        return None

    def request(self, msg_type: str, payload: dict | None = None, timeout: float = 30) -> Optional[dict]:
        """Send a message and wait for a response.

        Simple request-response pattern. Not suitable if multiple
        messages may arrive between request and response.
        """
        if not self.send_message(msg_type, payload):
            return None
        return self.wait_for_message(timeout)

    def disconnect(self):
        """Gracefully disconnect."""
        self._running = False
        self._connected = False
        if self._ws:
            try:
                self._ws.close()
            except Exception:
                pass
        logger.info("Disconnected from server.")


def create_default_callback(print_messages: bool = True):
    """Create a default message callback that prints to console."""
    def callback(data):
        msg_type = data.get("type", "?")
        success = data.get("success", False)
        message = data.get("message", "")

        if not print_messages:
            return

        prefix = "[OK]" if success else "[FAIL]"
        print(f"\n{prefix} {msg_type}: {message}")

        extra = data.get("data", {})
        if extra:
            if "matched_name" in extra:
                print(f"   Matched: {extra['matched_name']}")
            if "confidence" in extra:
                print(f"   Confidence: {extra['confidence']:.0%}")
            if "door_opened" in extra:
                print(f"   Door opened: {extra['door_opened']}")

    return callback
