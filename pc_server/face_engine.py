"""
Face recognition engine.
Handles face detection, encoding computation, and comparison.
Uses the face_recognition library (dlib backend).
"""
import logging
from io import BytesIO
from typing import Optional

import face_recognition
import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)


class NoFaceError(Exception):
    """No face detected in the image."""

    def __init__(self):
        super().__init__("No face detected in the image. Please look directly at the camera.")


class MultipleFacesError(Exception):
    """Multiple faces detected in the image."""

    def __init__(self, count: int):
        self.count = count
        super().__init__(f"Multiple faces detected ({count}). Only one person should be in frame.")


def encode_face(
    image_bytes: bytes,
    max_width: int = 800,
    model: str = "hog",
) -> np.ndarray:
    """Extract face encoding from image bytes.

    Args:
        image_bytes: Raw JPEG/PNG image bytes
        max_width: Resize image to this max width for consistent processing
        model: "hog" (faster, CPU) or "cnn" (more accurate, needs GPU)

    Returns:
        128-dimensional face encoding vector

    Raises:
        NoFaceError: If no face is found
        MultipleFacesError: If more than one face is found
    """
    # Load and optionally resize
    img = Image.open(BytesIO(image_bytes))
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")

    if img.width > max_width:
        ratio = max_width / img.width
        new_height = int(img.height * ratio)
        img = img.resize((max_width, new_height), Image.LANCZOS)

    img_array = np.array(img)

    # Detect face locations first (for better error messages)
    face_locations = face_recognition.face_locations(img_array, model=model)

    if len(face_locations) == 0:
        logger.warning("No face detected in image (%dx%d)", img.width, img.height)
        raise NoFaceError()

    if len(face_locations) > 1:
        logger.warning(
            "Multiple faces detected: %d faces in image (%dx%d)",
            len(face_locations),
            img.width,
            img.height,
        )
        raise MultipleFacesError(len(face_locations))

    # Compute encoding for the single detected face
    encodings = face_recognition.face_encodings(
        img_array, known_face_locations=face_locations
    )

    if len(encodings) == 0:
        # Rare edge case: face was located but encoding failed
        raise NoFaceError()

    return encodings[0]


def compare_face(
    unknown_encoding: np.ndarray,
    known_faces: dict[str, list[np.ndarray]],
    tolerance: float = 0.5,
) -> Optional[dict]:
    """Compare an unknown face encoding against all registered faces.

    Args:
        unknown_encoding: 128-dim face encoding to identify
        known_faces: Dict mapping name -> list of stored encodings
        tolerance: Max distance for a match (lower = stricter, 0.4-0.6 typical)

    Returns:
        {"name": str, "distance": float, "confidence": float} if matched,
        None if no match found
    """
    if not known_faces:
        logger.warning("No registered faces to compare against")
        return None

    best_distance = float("inf")
    best_name = None

    for name, encodings_list in known_faces.items():
        if not encodings_list:
            continue
        distances = face_recognition.face_distance(encodings_list, unknown_encoding)
        min_dist = float(np.min(distances))
        logger.debug("  '%s': min distance = %.4f", name, min_dist)
        if min_dist < best_distance:
            best_distance = min_dist
            best_name = name

    if best_name is None or best_distance >= tolerance:
        logger.info(
            "No match found. Best: '%s' at distance %.4f (tolerance: %.2f)",
            best_name or "n/a",
            best_distance,
            tolerance,
        )
        return None

    # Confidence: lower distance = higher confidence
    confidence = max(0.0, min(1.0, 1.0 - (best_distance / tolerance)))

    logger.info(
        "Match found: '%s' (distance: %.4f, confidence: %.1f%%)",
        best_name,
        best_distance,
        confidence * 100,
    )

    return {
        "name": best_name,
        "distance": round(best_distance, 4),
        "confidence": round(confidence, 4),
    }


def validate_image(image_bytes: bytes) -> dict:
    """Quick validation: check if image contains exactly one face.

    Returns:
        {"valid": bool, "face_count": int, "message": str}
    """
    try:
        img = Image.open(BytesIO(image_bytes))
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        img_array = np.array(img)
        face_locations = face_recognition.face_locations(img_array, model="hog")
        count = len(face_locations)

        if count == 0:
            return {"valid": False, "face_count": 0, "message": "No face detected"}
        elif count > 1:
            return {
                "valid": False,
                "face_count": count,
                "message": f"Multiple faces detected: {count}",
            }
        else:
            return {"valid": True, "face_count": 1, "message": "OK"}

    except Exception as e:
        return {"valid": False, "face_count": 0, "message": f"Image error: {str(e)}"}
