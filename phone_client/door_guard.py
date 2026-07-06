"""
Door Guard Mode - For the phone mounted at the door.
Runs continuously, waiting for someone to press Enter for face recognition.

Usage: python door_guard.py
"""
import sys
import os
import time
import logging
import threading

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)
logging.getLogger("websocket").setLevel(logging.WARNING)

from phone_client.config import load_config, save_default_config
from phone_client.client import DoorClient, create_default_callback
from phone_client.camera import capture_and_encode, check_camera_available, CameraError


class DoorGuard:
    """Door guard mode - single purpose: capture face and open door."""

    def __init__(self):
        save_default_config()
        self.config = load_config()
        self.client = DoorClient(
            server_host=self.config.server_host,
            server_port=self.config.server_port,
            auth_key=self.config.auth_key,
            max_retries=50,  # Keep retrying forever
            base_delay=2.0,
        )
        self.connected = False

    def connect(self):
        """Connect to PC server."""
        logger.info("Connecting to %s:%d...",
                     self.config.server_host, self.config.server_port)
        if self.client.connect():
            self.connected = True
            logger.info("Connected to server!")
            return True
        return False

    def check_camera(self):
        """Verify camera works."""
        if check_camera_available():
            logger.info("Camera: OK")
            return True
        logger.error("Camera NOT available!")
        logger.error("Install Termux:API and run: pkg install termux-api")
        return False

    def capture_and_verify(self) -> bool:
        """Capture face photo and send for verification + door open.
        Returns True if door was opened.
        """
        if not self.connected:
            logger.error("Not connected to server!")
            return False

        print("\n" + "=" * 40)
        print("  Face Recognition Door Entry")
        print("=" * 40)
        print()
        print("  Look at the camera...")
        print()

        # Capture photo
        try:
            encoded = capture_and_encode(
                camera_id=self.config.camera_id,
                max_width=800,
            )
            if not encoded:
                print("  Failed to capture photo!")
                return False
        except CameraError as e:
            print(f"  Camera error: {e}")
            return False

        # Send open_door request
        print("  Photo captured. Verifying...")
        if not self.client.send_message("open_door"):
            print("  Failed to send request!")
            return False

        # Wait for capture_request (server asking for the photo)
        msg = self.client.wait_for_message(timeout=15)
        if msg is None or msg.get("type") != "capture_request":
            print(f"  Server error: {msg.get('message', 'No response') if msg else 'Timeout'}")
            return False

        # Send the photo
        self.client.send_message("face_data", {
            "image": encoded,
            "photo_index": 1,
        })

        # Wait for door_result
        msg = self.client.wait_for_message(timeout=30)
        if msg is None:
            print("  Timeout waiting for verification!")
            return False

        msg_type = msg.get("type", "")
        success = msg.get("success", False)
        message = msg.get("message", "")
        data = msg.get("data", {})

        print()
        if success and msg_type == "door_result":
            print("  *** ACCESS GRANTED! ***")
            print(f"  Welcome, {data.get('matched_name', '?')}!")
            print(f"  Door opened!")
            print()
            return True
        else:
            print(f"  *** ACCESS DENIED ***")
            print(f"  {message}")
            print()
            return False

    def run(self):
        """Main loop - keep running at the door."""
        print("=" * 50)
        print("  DOOR GUARD MODE")
        print("  Face recognition door entry")
        print("=" * 50)

        if not self.check_camera():
            return

        # Connect to server (retry until success)
        while not self.connect():
            print("  Retrying in 2 seconds...")
            time.sleep(2)

        # Main loop: wait for people and verify
        print()
        print("  Ready! Press Enter when someone wants to enter...")
        print("  (Or type 'q' to quit)")
        print()

        try:
            while self.connected:
                cmd = input("  >>> ").strip().lower()
                if cmd == 'q':
                    break
                else:
                    self.capture_and_verify()
        except KeyboardInterrupt:
            print("\n  Shutting down...")

        self.client.disconnect()
        print("Bye!")


if __name__ == "__main__":
    DoorGuard().run()
