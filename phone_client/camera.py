"""
Camera interface for Termux on Android.
Uses termux-camera-photo to capture images.
"""
import base64
import logging
import subprocess
import os
from pathlib import Path

logger = logging.getLogger(__name__)


class CameraError(Exception):
    """Camera-related errors."""
    pass


def check_camera_available() -> bool:
    """Verify that termux-camera-photo is available."""
    try:
        result = subprocess.run(
            ["which", "termux-camera-photo"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.returncode == 0
    except Exception:
        return False


def get_camera_count() -> int:
    """Get number of available cameras."""
    try:
        result = subprocess.run(
            ["termux-camera-info"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            # Count camera entries in JSON output
            import json
            info = json.loads(result.stdout)
            return len(info) if isinstance(info, list) else 0
    except Exception:
        pass
    return 1  # Assume at least one camera


def capture_photo(
    output_path: str = "/data/data/com.termux/files/home/door_capture.jpg",
    camera_id: int = 0,
    timeout: int = 10,
) -> bool:
    """Capture a photo using termux-camera-photo.

    Args:
        output_path: Where to save the photo
        camera_id: 0 = back camera, 1 = front camera
        timeout: Max seconds to wait for capture

    Returns:
        True if capture succeeded

    Raises:
        CameraError: If termux-camera-photo is not available or fails
    """
    if not check_camera_available():
        raise CameraError(
            "termux-camera-photo not found. "
            "Make sure Termux:API app is installed and 'pkg install termux-api' was run."
        )

    # Remove existing file
    if os.path.exists(output_path):
        os.remove(output_path)

    try:
        result = subprocess.run(
            ["termux-camera-photo", "-c", str(camera_id), output_path],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if result.returncode != 0:
            error_msg = result.stderr.strip() or "Unknown camera error"
            raise CameraError(f"Camera capture failed: {error_msg}")

        if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
            raise CameraError("Camera capture produced no image file")

        file_size_kb = os.path.getsize(output_path) / 1024
        logger.info(
            "Photo captured: %s (%.1f KB, camera %d)",
            output_path,
            file_size_kb,
            camera_id,
        )
        return True

    except subprocess.TimeoutExpired:
        raise CameraError(f"Camera capture timed out after {timeout}s")
    except CameraError:
        raise
    except Exception as e:
        raise CameraError(f"Camera error: {e}")


def capture_and_encode(
    output_path: str = "/data/data/com.termux/files/home/door_capture.jpg",
    camera_id: int = 0,
    max_width: int = 800,
) -> str | None:
    """Capture a photo and return as base64-encoded string.

    Args:
        output_path: Temporary file path for the photo
        camera_id: Camera ID (0=back, 1=front)
        max_width: Resize image to max this width before encoding

    Returns:
        Base64-encoded JPEG string, or None if capture fails
    """
    capture_photo(output_path, camera_id=camera_id)

    # Read the file
    with open(output_path, "rb") as f:
        image_bytes = f.read()

    # Optional: resize before encoding to save bandwidth
    if max_width:
        try:
            from PIL import Image
            from io import BytesIO

            img = Image.open(BytesIO(image_bytes))
            if img.width > max_width:
                ratio = max_width / img.width
                new_height = int(img.height * ratio)
                img = img.resize((max_width, new_height), Image.LANCZOS)
                buf = BytesIO()
                img.save(buf, format="JPEG", quality=75)
                image_bytes = buf.getvalue()
                logger.debug(
                    "Resized image: %dx%d -> %dx%d",
                    img.width if max_width else 0,
                    img.height if max_width else 0,
                    max_width,
                    new_height,
                )
        except ImportError:
            # PIL not available on phone; send full size
            pass

    encoded = base64.b64encode(image_bytes).decode("ascii")
    logger.info("Image encoded: %d bytes -> %d base64 chars", len(image_bytes), len(encoded))
    return encoded
