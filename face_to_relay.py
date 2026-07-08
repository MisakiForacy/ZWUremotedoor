"""
人脸识别 + 中继开门 完整链路
PC 摄像头 → 人脸识别 → 匹配 → 发指令给手机中继 → 开门

Usage: python face_to_relay.py
"""
import cv2, numpy as np, face_recognition, json, urllib.request, time
from pathlib import Path

# Config
RELAY_URL = "http://192.168.107.35:8766/open"
FACES_FILE = "faces.json"
TOLERANCE = 0.5
DETECTION_MODEL = "hog"

def load_faces():
    path = Path(FACES_FILE)
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return {n: [np.array(e) for e in encs] for n, encs in json.load(f).items()}

def relay_open():
    """Call phone relay to open door."""
    try:
        with urllib.request.urlopen(RELAY_URL, timeout=5) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        return {"success": False, "message": str(e)}

def main():
    known = load_faces()
    if not known:
        print("No faces! Run: python register_face.py <name> --count 10")
        return

    print(f"Faces: {', '.join(known.keys())} | Tolerance: {TOLERANCE}")
    print(f"Relay: {RELAY_URL}")
    print("SPACE=Open | ESC=Quit\n")

    cap = cv2.VideoCapture(0)
    last_open, msg, msg_color = 0, "", (255, 255, 255)

    while True:
        ret, frame = cap.read()
        if not ret: break
        frame = cv2.flip(frame, 1)
        h, w = frame.shape[:2]

        # Face detection + recognition
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        locs = face_recognition.face_locations(rgb, model=DETECTION_MODEL)
        encodings = face_recognition.face_encodings(rgb, locs) if locs else []

        for (top, right, bottom, left), enc_vec in zip(locs, encodings):
            best_name, best_dist = "Unknown", float("inf")
            for name, stored in known.items():
                dists = face_recognition.face_distance(stored, enc_vec)
                min_d = float(min(dists))
                if min_d < best_dist:
                    best_dist, best_name = min_d, name

            matched = best_dist < TOLERANCE
            color = (0, 255, 0) if matched else (0, 0, 255)
            cv2.rectangle(frame, (left, top), (right, bottom), color, 2)
            label = f"{best_name} ({best_dist:.2f})" if matched else f"? ({best_dist:.2f})"
            cv2.putText(frame, label, (left, top - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        cv2.putText(frame, f"Faces:{len(known)} | SPACE=Open | ESC=Quit",
                    (10, h - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (180, 180, 180), 1)

        if msg and time.time() - last_open < 3:
            cv2.putText(frame, msg, (10, 35), cv2.FONT_HERSHEY_SIMPLEX, 0.7, msg_color, 2)

        cv2.imshow("Face Entry -> Phone Relay", frame)
        key = cv2.waitKey(1) & 0xFF

        if key == 27: break
        if key == 32 and time.time() - last_open > 3:
            last_open = time.time()
            rgb2 = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            locs2 = face_recognition.face_locations(rgb2, model=DETECTION_MODEL)
            encs2 = face_recognition.face_encodings(rgb2, locs2) if locs2 else []

            matched_name = None
            for enc_vec in encs2:
                for name, stored in known.items():
                    if float(min(face_recognition.face_distance(stored, enc_vec))) < TOLERANCE:
                        matched_name = name; break

            if matched_name:
                msg_color = (0, 255, 0)
                print(f"MATCH: {matched_name}")
                print(f"[PC] Sending open command to phone relay...")
                result = relay_open()
                if result.get("success"):
                    msg = f"Welcome {matched_name}! Door opened!"
                    print(f"[PC] *** {msg} ***")
                else:
                    msg = f"{matched_name}: relay error"
                    msg_color = (0, 255, 255)
                    print(f"[PC] Relay: {result}")
            else:
                msg = "Not recognized!"
                msg_color = (0, 0, 255)
                print("No match")

    cap.release(); cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
