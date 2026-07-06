"""
Face Recognition Door Open - pure dlib (CNN detection)
SPACE: verify + open door | ESC: quit

Usage: python face_open_door.py
"""
import cv2, numpy as np, face_recognition, json, base64, urllib.request, urllib.parse, pyaes, time
from pathlib import Path

# Config
DOOR_API = "http://172.18.1.70:18080/api/mobile"
AES_KEY = b"abcdef0123456789"
AES_IV = b"abcdef0123456789"
JWT = "eyJhbGciOiJIUzI1NiJ9.eyJqdGkiOiJ3eDM0ZDg1ZDJkMGFhNTdmOGUiLCJpYXQiOjE3ODI3MjU2MDksInN1YiI6IjIwMjMwMTM5OTAiLCJleHAiOjE3ODUzMTc2MDl9.hdFHslyb32MB_jyweXq7h9FlablM3AuSFzTWTRzuSQ8"
FACES_FILE = "faces.json"
TOLERANCE = 0.5
DETECTION_MODEL = "hog"  # "hog" = fast, "cnn" = accurate (slower)

def pad(d, s=16): return d + bytes([s - len(d) % s] * (s - len(d) % s))
def unpad(d): return d[:-d[-1]] if 0 < d[-1] <= 16 else d
def enc(s):
    d = pad(s.encode()); m = pyaes.AESModeOfOperationCBC(AES_KEY, iv=AES_IV)
    return base64.b64encode(b"".join(m.encrypt(d[i:i+16]) for i in range(0, len(d), 16))).decode()
def dec(s):
    d = base64.b64decode(s); m = pyaes.AESModeOfOperationCBC(AES_KEY, iv=AES_IV)
    return unpad(b"".join(m.decrypt(d[i:i+16]) for i in range(0, len(d), 16))).decode()

def door_api(endpoint, params=None, method="POST"):
    e = enc(json.dumps(params or {}, ensure_ascii=False))
    url = f"{DOOR_API}/{endpoint}"
    h = {"zhangmenWebappToken": JWT, "Content-Type": "application/x-www-form-urlencoded"}
    if method == "GET":
        url = f"{url}?str={urllib.parse.quote(e)}"
        req = urllib.request.Request(url, headers=h, method="GET")
    else:
        req = urllib.request.Request(url, data=e.encode(), headers=h, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(dec(r.read().decode()))

def load_faces():
    path = Path(FACES_FILE)
    if not path.exists(): return {}
    with open(path, "r", encoding="utf-8") as f:
        return {name: [np.array(e) for e in encs] for name, encs in json.load(f).items()}

def open_door():
    try:
        r = door_api("doors", method="GET")
        if r.get("result") != 0: return f"API: {r.get('message')}"
        d = r["data"][0]
        rr = door_api("remote-door-open", {"doorCode": d["code"]})
        return f"OPENED: {d['doorInfo']}" if rr.get("result") == 0 else f"Failed: {rr.get('message')}"
    except Exception as e: return f"Error: {e}"

def main():
    known = load_faces()
    if not known:
        print("No faces! Run: python register_face.py <name> --count 10"); return

    print(f"Faces: {', '.join(known.keys())} | Tolerance: {TOLERANCE} | Model: {DETECTION_MODEL}")
    print("SPACE=Open | ESC=Quit\n")

    cap = cv2.VideoCapture(0)
    last_open, msg, msg_color = 0, "", (255, 255, 255)

    while True:
        ret, frame = cap.read()
        if not ret: break
        frame = cv2.flip(frame, 1)
        h, w = frame.shape[:2]

        # Direct dlib face detection + encoding (same as registration)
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

        cv2.imshow("Face Entry", frame)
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
                msg = f"Welcome {matched_name}! Opening..."
                msg_color = (0, 255, 0)
                print(f"MATCH: {matched_name}")
                result = open_door()
                msg = f"{matched_name}: {result}"
                print(msg)
            else:
                msg = "Not recognized!"
                msg_color = (0, 0, 255)
                print("No match")

    cap.release(); cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
