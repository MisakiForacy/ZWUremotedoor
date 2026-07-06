"""
Face Registration Script - Use PC webcam to register faces.
Run this first to register each person who needs door access.

Usage: python register_face.py
"""
import sys
import os
import json
import numpy as np
from pathlib import Path

# Check if OpenCV is available
try:
    import cv2
except ImportError:
    print("OpenCV not installed. Installing...")
    os.system("pip install opencv-python -q")
    import cv2

import face_recognition


def register_face(name: str, faces_file: str = "faces.json", num_photos: int = 5):
    """Register a face using the PC webcam.

    Args:
        name: Person's name
        faces_file: Path to the faces JSON database
        num_photos: Number of photos to capture
    """
    print(f"\nRegistering face for: {name}")
    print(f"Will capture {num_photos} photos.")
    print("Please look at the camera from different angles.")
    print()

    # Load existing faces
    faces_data = {}
    faces_path = Path(faces_file)
    if faces_path.exists():
        with open(faces_path, "r", encoding="utf-8") as f:
            faces_data = json.load(f)

    if name in faces_data:
        print(f"WARNING: '{name}' already exists!")
        ans = input("Add more photos? (y/n): ").strip().lower()
        if ans != 'y':
            return

    # Open webcam
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("ERROR: Cannot open webcam!")
        print("Make sure your camera is connected and not in use.")
        return

    print("Press SPACE to capture a photo, ESC to cancel.")
    print()

    encodings = []
    photo_count = 0

    while photo_count < num_photos:
        ret, frame = cap.read()
        if not ret:
            print("Failed to read frame")
            break

        # Mirror the frame
        frame = cv2.flip(frame, 1)

        # Draw info
        h, w = frame.shape[:2]
        cv2.putText(frame, f"{name} - Photo {photo_count+1}/{num_photos}",
                    (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        cv2.putText(frame, "SPACE: Capture | ESC: Cancel",
                    (20, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

        # Detect face in real-time
        small_frame = cv2.resize(frame, (0, 0), fx=0.5, fy=0.5)
        rgb = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)
        face_locations = face_recognition.face_locations(rgb)

        for top, right, bottom, left in face_locations:
            top *= 2; right *= 2; bottom *= 2; left *= 2
            cv2.rectangle(frame, (left, top), (right, bottom), (0, 255, 0), 2)

        if face_locations:
            cv2.putText(frame, "Face detected!",
                        (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
        else:
            cv2.putText(frame, "No face detected",
                        (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)

        cv2.imshow("Face Registration", frame)
        key = cv2.waitKey(50) & 0xFF

        if key == 27:  # ESC
            print("\nCancelled.")
            break
        elif key == 32:  # SPACE
            if len(face_locations) == 0:
                print("  No face detected! Please look at the camera.")
                continue
            if len(face_locations) > 1:
                print("  Multiple faces! Only one person at a time.")
                continue

            # Compute encoding (scale locations from half-size to full-size)
            rgb_full = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            scaled_locations = [(t*2, r*2, b*2, l*2) for (t, r, b, l) in face_locations]
            encoding = face_recognition.face_encodings(rgb_full, scaled_locations)[0]

            encodings.append(encoding.tolist())
            photo_count += 1
            print(f"  Photo {photo_count}/{num_photos} captured!")

            # Flash green
            cv2.putText(frame, "CAPTURED!", (w//2-80, h//2),
                       cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 255, 0), 3)
            cv2.imshow("Face Registration", frame)
            cv2.waitKey(300)

    cap.release()
    cv2.destroyAllWindows()

    if encodings:
        # Save to database
        if name not in faces_data:
            faces_data[name] = []
        faces_data[name].extend(encodings)

        # Trim to max 10 encodings per person
        if len(faces_data[name]) > 10:
            faces_data[name] = faces_data[name][-10:]

        with open(faces_path, "w", encoding="utf-8") as f:
            json.dump(faces_data, f, ensure_ascii=False, indent=2)

        print(f"\n*** Face registered for '{name}'! ***")
        print(f"Total encodings for '{name}': {len(faces_data[name])}")
        print(f"Saved to: {faces_path}")
    else:
        print("\nNo photos captured. Registration cancelled.")


def list_faces(faces_file: str = "faces.json"):
    """List registered faces."""
    faces_path = Path(faces_file)
    if not faces_path.exists():
        print("No faces registered yet.")
        return
    with open(faces_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    print("\nRegistered faces:")
    for name, encodings in data.items():
        print(f"  {name}: {len(encodings)} encoding(s)")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Face Registration Tool")
    parser.add_argument("name", nargs="?", help="Person's name to register")
    parser.add_argument("--list", "-l", action="store_true", help="List registered faces")
    parser.add_argument("--delete", "-d", help="Delete a person's face data")
    parser.add_argument("--count", "-n", type=int, default=5, help="Number of photos (default: 5)")

    args = parser.parse_args()

    if args.list:
        list_faces()
    elif args.delete:
        faces_path = Path("faces.json")
        if faces_path.exists():
            with open(faces_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if args.delete in data:
                del data[args.delete]
                with open(faces_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                print(f"Deleted face data for '{args.delete}'")
            else:
                print(f"'{args.delete}' not found")
        else:
            print("No faces file found")
    elif args.name:
        register_face(args.name, num_photos=args.count)
    else:
        print("Usage:")
        print("  python register_face.py <name>        # Register a face")
        print("  python register_face.py --list         # List registered faces")
        print("  python register_face.py --delete <name> # Delete a face")
