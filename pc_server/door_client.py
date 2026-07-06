"""
Door controller API client.
Handles encrypted HTTP communication with the door controller at 172.18.1.70:18080.
Uses AES-128-CBC encryption matching the "掌门灵通" app protocol.
"""
import logging
import json
import base64
import urllib.request
import urllib.parse
import time

import pyaes

logger = logging.getLogger(__name__)

# AES key/IV from the app's JS
AES_KEY = b"abcdef0123456789"
AES_IV = b"abcdef0123456789"


class DoorClient:
    """HTTP client for the door controller."""

    def __init__(
        self,
        base_url: str = "http://172.18.1.70:18080/api/mobile",
        jwt_token: str = "",
        timeout: int = 5,
        retry_count: int = 1,
    ):
        self.base_url = base_url.rstrip("/")
        self.jwt_token = jwt_token
        self.timeout = timeout
        self.retry_count = retry_count
        self._check_token_expiry()

    # ============================================================
    # AES Encryption (matches the app's CryptoJS usage)
    # ============================================================
    @staticmethod
    def _pad(data: bytes, block_size: int = 16) -> bytes:
        pad_len = block_size - (len(data) % block_size)
        return data + bytes([pad_len] * pad_len)

    @staticmethod
    def _unpad(data: bytes) -> bytes:
        pad_len = data[-1]
        if 0 < pad_len <= 16:
            return data[:-pad_len]
        return data

    @staticmethod
    def _encrypt(plaintext: str) -> str:
        data = DoorClient._pad(plaintext.encode("utf-8"))
        mode = pyaes.AESModeOfOperationCBC(AES_KEY, iv=AES_IV)
        encrypted = b"".join(
            mode.encrypt(data[i:i+16]) for i in range(0, len(data), 16)
        )
        return base64.b64encode(encrypted).decode("ascii")

    @staticmethod
    def _decrypt(ciphertext_b64: str) -> str:
        data = base64.b64decode(ciphertext_b64)
        mode = pyaes.AESModeOfOperationCBC(AES_KEY, iv=AES_IV)
        decrypted = b"".join(
            mode.decrypt(data[i:i+16]) for i in range(0, len(data), 16)
        )
        return DoorClient._unpad(decrypted).decode("utf-8")

    # ============================================================
    # API Call
    # ============================================================
    def _api_call(self, endpoint: str, params: dict = None, method: str = "POST") -> dict:
        """Make an encrypted API call to the door controller."""
        json_str = json.dumps(params or {}, ensure_ascii=False)
        encrypted = self._encrypt(json_str)
        url = f"{self.base_url}/{endpoint}"

        headers = {
            "zhangmenWebappToken": self.jwt_token,
            "Content-Type": "application/x-www-form-urlencoded",
        }

        if method == "GET":
            url = f"{url}?str={urllib.parse.quote(encrypted)}"
            req = urllib.request.Request(url, headers=headers, method="GET")
        else:
            req = urllib.request.Request(
                url, data=encrypted.encode("ascii"), headers=headers, method="POST"
            )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                decrypted = self._decrypt(resp.read().decode("ascii"))
                return json.loads(decrypted)
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode(errors="replace")
                decrypted = self._decrypt(body)
                return json.loads(decrypted)
            except Exception:
                return {"result": -1, "message": f"HTTP {e.code}"}
        except Exception as e:
            return {"result": -1, "message": str(e)}

    # ============================================================
    # Public API
    # ============================================================
    async def open_door(self, door_code: str = "") -> dict:
        """Send the door open command.

        Args:
            door_code: The door's code (from the doors list).
                       If empty, auto-discovers from doors list.

        Returns:
            {"success": bool, "message": str}
        """
        # If no door_code, get it from the doors list
        if not door_code:
            doors_result = await self.get_doors()
            if doors_result.get("success"):
                doors = doors_result.get("doors", [])
                if doors:
                    door_code = doors[0].get("code", "")
                    logger.info("Auto-selected door: %s (code=%s)", doors[0].get("doorInfo"), door_code)

        if not door_code:
            return {"success": False, "message": "No door code available"}

        for attempt in range(self.retry_count + 1):
            result = self._api_call("remote-door-open", {"doorCode": door_code})
            logger.info(
                "Door API: remote-door-open (attempt %d/%d) -> result=%d, message=%s",
                attempt + 1,
                self.retry_count + 1,
                result.get("result", -1),
                result.get("message", "?"),
            )

            if result.get("result") == 0:
                return {
                    "success": True,
                    "message": result.get("message", "Door opened"),
                }

            if attempt < self.retry_count:
                time.sleep(2)

        return {
            "success": False,
            "message": result.get("message", "Door open failed"),
        }

    async def get_doors(self) -> dict:
        """Get list of available doors."""
        result = self._api_call("doors", method="GET")
        if result.get("result") == 0:
            return {
                "success": True,
                "doors": result.get("data", []),
            }
        return {
            "success": False,
            "message": result.get("message", "Failed to get doors"),
        }

    async def check_status(self) -> dict:
        """Check door controller reachability."""
        try:
            result = self._api_call("doors", method="GET")
            if result.get("result") == 0:
                doors = result.get("data", [])
                return {
                    "reachable": True,
                    "message": f"Connected, {len(doors)} door(s) found",
                }
            return {"reachable": True, "message": result.get("message", "?")}
        except Exception as e:
            return {"reachable": False, "message": str(e)}

    async def discover_endpoint(self):
        """Not needed - endpoint is known. Left for compatibility."""
        return "/api/mobile/remote-door-open"

    # ============================================================
    # JWT Token Check
    # ============================================================
    def _check_token_expiry(self):
        """Decode JWT and check expiration."""
        try:
            parts = self.jwt_token.split(".")
            if len(parts) != 3:
                return
            payload = parts[1]
            padding = 4 - len(payload) % 4
            if padding != 4:
                payload += "=" * padding
            claims = json.loads(base64.urlsafe_b64decode(payload))

            exp = claims.get("exp", 0)
            now = time.time()
            remaining_days = (exp - now) / 86400

            if remaining_days <= 0:
                logger.error("JWT token EXPIRED!")
            elif remaining_days < 7:
                logger.warning("JWT token expires in %.1f days", remaining_days)
            else:
                logger.info("JWT token valid for %.0f days", remaining_days)
        except Exception:
            pass
