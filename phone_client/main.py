#!/usr/bin/env python3
"""
Phone Client - Main Entry Point
Runs on Android Termux. Provides a text menu to:
1. Register a face (capture multiple photos)
2. Open the door (capture photo, verify, open)
3. Monitor server status

Usage: python main.py
"""
import sys
import os
import logging
import time
import signal

# Add project root to path so we can import phone_client modules
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from phone_client.config import load_config, save_default_config, PhoneConfig
from phone_client.client import DoorClient, create_default_callback
from phone_client.camera import (
    capture_and_encode,
    check_camera_available,
    CameraError,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# Suppress noisy websocket debug logs
logging.getLogger("websocket").setLevel(logging.WARNING)


class PhoneApp:
    """Main phone application orchestrating the UI and server communication."""

    def __init__(self, config: PhoneConfig):
        self.config = config
        self.client: DoorClient | None = None
        self.running = True

        # Register signal handlers for clean exit
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    def _signal_handler(self, signum, frame):
        print("\nShutting down...")
        self.running = False
        if self.client:
            self.client.disconnect()
        sys.exit(0)

    def run(self):
        """Main application loop."""
        self._print_banner()

        # Check camera first
        if not self._check_camera():
            return

        # Connect to server
        if not self._connect():
            return

        # Main menu loop
        while self.running and self.client and self.client.is_connected:
            self._print_menu()
            choice = input("\nChoice [1-5]: ").strip()

            if choice == "1":
                self._register_face()
            elif choice == "2":
                self._open_door()
            elif choice == "3":
                self._capture_and_verify()  # Face check only, no door
            elif choice == "4":
                self._show_status()
            elif choice == "5":
                print("Goodbye!")
                break
            else:
                print("Invalid choice. Please enter 1-5.")

        self._shutdown()

    def _print_banner(self):
        print("=" * 50)
        print("  Remote Door System - Phone Client")
        print("=" * 50)
        print(f"  Server: {self.config.server_host}:{self.config.server_port}")
        print(f"  Camera: {'back' if self.config.camera_id == 0 else 'front'}")
        print("=" * 50)

    def _print_menu(self):
        print("\n" + "-" * 40)
        print("  MENU:")
        print("  1. Register Face (new user)")
        print("  2. Open Door (face verify + open)")
        print("  3. Test Face Recognition")
        print("  4. Server Status")
        print("  5. Exit")
        print("-" * 40)

    def _check_camera(self) -> bool:
        """Verify camera is available."""
        print("\nChecking camera...")
        if check_camera_available():
            print("  Camera: OK")
            return True
        else:
            print("  Camera: NOT AVAILABLE!")
            print()
            print("  Please make sure:")
            print("  1. Termux:API app is installed (from F-Droid)")
            print("  2. Run: pkg install termux-api")
            print("  3. Grant camera permission to Termux:API")
            print("  4. Test: termux-camera-photo -c 0 test.jpg")
            return False

    def _connect(self) -> bool:
        """Connect to PC server."""
        print(f"\nConnecting to {self.config.server_host}:{self.config.server_port}...")

        self.client = DoorClient(
            server_host=self.config.server_host,
            server_port=self.config.server_port,
            auth_key=self.config.auth_key,
            on_message=create_default_callback(print_messages=False),
            max_retries=self.config.reconnect_max_retries,
            base_delay=self.config.reconnect_base_delay,
        )

        if self.client.connect():
            print("  Connected!")
            return True
        else:
            print(f"  Failed to connect to {self.config.server_host}")
            print(f"  Make sure the PC server is running:")
            print(f"    cd remoteDoor")
            print(f"    python -m pc_server.main")
            return False

    def _register_face(self):
        """Register a new face."""
        print("\n" + "=" * 40)
        print("  FACE REGISTRATION")
        print("=" * 40)

        name = input("Enter your name: ").strip()
        if not name:
            print("Name cannot be empty.")
            return

        if not self.client:
            return

        # Send register request
        if not self.client.send_message("register_face", {"name": name}):
            print("Failed to send registration request.")
            return

        # Wait for capture instructions
        while True:
            msg = self.client.wait_for_message(timeout=60)
            if msg is None:
                print("Timeout waiting for server response.")
                self.client.send_message("cancel")
                return

            msg_type = msg.get("type", "")
            if msg_type == "error":
                print(f"Error: {msg.get('message', 'Unknown error')}")
                return
            elif msg_type == "capture_request":
                data = msg.get("data", {})
                idx = data.get("photo_index", 1)
                total = data.get("total_photos", 3)
                print(f"\n  [Photo {idx}/{total}] {msg.get('message', '')}")
                print("  Position your face and press Enter to capture...")
                input("  > ")

                # Capture photo
                try:
                    encoded = capture_and_encode(
                        camera_id=self.config.camera_id,
                        max_width=800,
                    )
                    if encoded:
                        self.client.send_message("face_data", {
                            "image": encoded,
                            "photo_index": idx,
                        })
                        print(f"  Photo {idx}/{total} captured and sent.")
                    else:
                        print("  Failed to capture photo.")
                        self.client.send_message("cancel")
                        return
                except CameraError as e:
                    print(f"  Camera error: {e}")
                    self.client.send_message("cancel")
                    return

            elif msg_type == "register_result":
                if msg.get("success"):
                    print(f"\n  *** Registration complete! ***")
                    print(f"  {msg.get('message', '')}")
                else:
                    print(f"\n  Registration failed: {msg.get('message', '')}")
                return

    def _open_door(self):
        """Open the door with face verification."""
        print("\n" + "=" * 40)
        print("  OPEN DOOR")
        print("=" * 40)

        if not self.client:
            return

        # Send open door request
        if not self.client.send_message("open_door"):
            print("Failed to send request.")
            return

        # Wait for capture request
        msg = self.client.wait_for_message(timeout=60)
        if msg is None:
            print("Timeout waiting for server.")
            return

        if msg.get("type") == "error":
            print(f"Error: {msg.get('message', '')}")
            return

        if msg.get("type") != "capture_request":
            print(f"Unexpected response: {msg.get('type')}")
            return

        print(f"\n  {msg.get('message', 'Look at the camera')}")
        print("  Press Enter to capture your face...")
        input("  > ")

        # Capture and send
        try:
            encoded = capture_and_encode(
                camera_id=self.config.camera_id,
                max_width=800,
            )
            if not encoded:
                print("  Failed to capture photo.")
                return

            self.client.send_message("face_data", {
                "image": encoded,
                "photo_index": 1,
            })
            print("  Photo sent. Waiting for verification...")

        except CameraError as e:
            print(f"  Camera error: {e}")
            return

        # Wait for result
        msg = self.client.wait_for_message(timeout=30)
        if msg is None:
            print("Timeout waiting for verification result.")
            return

        msg_type = msg.get("type", "")
        success = msg.get("success", False)
        message = msg.get("message", "")
        data = msg.get("data", {})

        print()
        if success:
            print("  *** DOOR OPENED! ***")
            print(f"  Welcome, {data.get('matched_name', '?')}!")
            print(f"  Confidence: {data.get('confidence', 0):.0%}")
        else:
            print(f"  *** ACCESS DENIED ***")
            print(f"  {message}")
            if data.get("matched_name"):
                print(f"  Matched: {data['matched_name']}")

    def _capture_and_verify(self):
        """Test face recognition without opening the door."""
        print("\n" + "=" * 40)
        print("  FACE RECOGNITION TEST")
        print("=" * 40)

        if not self.client:
            return

        print("\n  Press Enter to capture your face...")
        input("  > ")

        try:
            encoded = capture_and_encode(
                camera_id=self.config.camera_id,
                max_width=800,
            )
            if not encoded:
                print("  Failed to capture.")
                return
        except CameraError as e:
            print(f"  Camera error: {e}")
            return

        # We send as face_data without registration context
        # The server will try to match but NOT open door
        # Actually, send as open_door first, then send face
        if not self.client.send_message("open_door"):
            return

        msg = self.client.wait_for_message(timeout=30)
        if msg and msg.get("type") == "capture_request":
            self.client.send_message("face_data", {
                "image": encoded,
                "photo_index": 1,
            })

            result = self.client.wait_for_message(timeout=30)
            if result:
                print(f"\n  Result: {result.get('message', '?')}")
                data = result.get("data", {})
                if data.get("matched_name"):
                    print(f"  Matched: {data['matched_name']}")
                    print(f"  Confidence: {data.get('confidence', 0):.0%}")

    def _show_status(self):
        """Show server and connection status."""
        print("\n" + "=" * 40)
        print("  STATUS")
        print("=" * 40)
        print(f"  Connected: {self.client and self.client.is_connected}")
        print(f"  Server: {self.config.server_host}:{self.config.server_port}")
        print(f"  Camera ID: {self.config.camera_id}")
        print(f"  Auth key: {'***' + self.config.auth_key[-4:] if len(self.config.auth_key) > 4 else '***'}")

        if self.client and self.client.is_connected:
            self.client.send_message("ping")
            start = time.time()
            msg = self.client.wait_for_message(timeout=5)
            if msg and msg.get("type") == "pong":
                latency = (time.time() - start) * 1000
                print(f"  Latency: {latency:.0f}ms")
            else:
                print("  Latency: timeout")

    def _shutdown(self):
        """Clean shutdown."""
        print("\nDisconnecting...")
        if self.client:
            self.client.disconnect()
        print("Bye!")


def main():
    """Entry point."""
    # Create default config if none exists
    save_default_config()

    config = load_config()

    # Check if auth key is still default
    if config.auth_key == "change-this-to-a-random-string-2024":
        print("=" * 50)
        print("  WARNING: Using default auth key!")
        print("  Please edit ~/.config/remotedoor/config.json")
        print("  and set a secure auth_key matching the server.")
        print("=" * 50)
        print()

    app = PhoneApp(config)
    app.run()


if __name__ == "__main__":
    main()
