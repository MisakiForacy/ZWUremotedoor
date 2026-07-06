"""
Face encoding persistence.
Stores 128-dimensional face encoding vectors in a JSON file.
Original images are NOT stored — only the encodings.
"""
import json
import shutil
import logging
from pathlib import Path
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)


class Storage:
    """Manages face encoding persistence via JSON file."""

    def __init__(self, filepath: str = "faces.json", backup: bool = True):
        self.filepath = Path(filepath)
        self.backup = backup
        self._data: dict[str, list[list[float]]] = {}
        self._load()

    def _load(self):
        """Load face encodings from JSON file."""
        if self.filepath.exists():
            try:
                with open(self.filepath, "r", encoding="utf-8") as f:
                    self._data = json.load(f)
                logger.info(
                    "Loaded %d registered persons from %s",
                    len(self._data),
                    self.filepath,
                )
            except (json.JSONDecodeError, IOError) as e:
                logger.error("Failed to load faces file: %s. Starting fresh.", e)
                self._data = {}
        else:
            logger.info("No existing faces file found. Starting fresh.")
            self._data = {}
            self._save()

    def _save(self):
        """Save face encodings to JSON file atomically."""
        if self.backup and self.filepath.exists():
            backup_path = self.filepath.with_suffix(".json.bak")
            shutil.copy2(self.filepath, backup_path)

        temp_path = self.filepath.with_suffix(".json.tmp")
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)

        temp_path.replace(self.filepath)
        logger.debug("Saved faces data to %s", self.filepath)

    def add_face(self, name: str, encoding: np.ndarray, max_per_person: int = 10):
        """Add a face encoding for a person.

        Args:
            name: Person's name/identifier
            encoding: 128-dimensional face encoding vector
            max_per_person: Maximum encodings to store per person
        """
        encoding_list = encoding.tolist()
        if name not in self._data:
            self._data[name] = []
            logger.info("Created new face entry for '%s'", name)

        self._data[name].append(encoding_list)

        # Keep only the most recent N encodings
        if len(self._data[name]) > max_per_person:
            self._data[name] = self._data[name][-max_per_person:]
            logger.debug("Trimmed encodings for '%s' to %d", name, max_per_person)

        self._save()
        logger.info(
            "Added encoding for '%s' (total: %d)", name, len(self._data[name])
        )

    def get_all_faces(self) -> dict[str, list[np.ndarray]]:
        """Return all stored faces as numpy arrays.

        Returns:
            Dict mapping name -> list of 128-dim encoding vectors
        """
        result = {}
        for name, encoding_lists in self._data.items():
            result[name] = [np.array(enc) for enc in encoding_lists]
        return result

    def list_faces(self) -> list[dict]:
        """List registered persons with encoding counts."""
        return [
            {"name": name, "photo_count": len(encodings)}
            for name, encodings in self._data.items()
        ]

    def delete_face(self, name: str) -> bool:
        """Delete all encodings for a person.

        Returns True if deleted, False if name not found.
        """
        if name not in self._data:
            logger.warning("Attempted to delete non-existent face '%s'", name)
            return False

        del self._data[name]
        self._save()
        logger.info("Deleted face entry for '%s'", name)
        return True

    def has_face(self, name: str) -> bool:
        """Check if a person is registered."""
        return name in self._data

    @property
    def face_count(self) -> int:
        """Return total number of registered persons."""
        return len(self._data)

    @property
    def total_encodings(self) -> int:
        """Return total number of stored encoding vectors."""
        return sum(len(encs) for encs in self._data.values())
