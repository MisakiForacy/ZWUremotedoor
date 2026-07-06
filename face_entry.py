"""
Face Entry System - PC as brain, phone as camera
1. SSH into phone, take photo
2. Download & face recognition on PC
3. If matched, open door via API

Usage: python face_entry.py
"""
import paramiko
import base64
import json
import urllib.request
import urllib.parse
import numpy as np
from io import BytesIO
from pathlib import Path
import pyaes

# ============================================================
# Config
# ============================================================
PHONE_IP = "10.236.19.233"
PHONE_SSH_PORT = 8022
PHONE_USER = "foracy"
PHONE_PASS = "fxy"
PHONE_HOME = "/data/data/com.termux/files/home"

DOOR_API = "http://172.18.1.70:18080/api/mobile"
AES_KEY = b"abcdef0123456789"
AES_IV = b"abcdef0123456789"
JWT = "eyJhbGciOiJIUzI1NiJ9.eyJqdGkiOiJ3eDM0ZDg1ZDJkMGFhNTdmOGUiLCJpYXQiOjE3ODI3MjU2MDksInN1YiI6IjIwMjMwMTM5OTAiLCJleHAiOjE3ODUzMTc2MDl9.hdFHslyb32MB_jyweXq7h9FlablM3AuSFzTWTRzuSQ8"

FACES_FILE = "faces.json"
TOLERANCE = 0.5

import face_recognition


# ============================================================
# AES (same as phone)
# ============================================================
def pad(d, s=16):
    return d + bytes([s - len(d) % s] * (s - len(d) % s))
def unpad(d):
    return d[:-d[-1]] if 0 < d[-1] <= 16 else d
def aes_enc(s):
    d = pad(s.encode())
    m = pyaes.AESModeOfOperationCBC(AES_KEY, iv=AES_IV)
    return base64.b64encode(b"".join(m.encrypt(d[i:i+16]) for i in range(0, len(d), 16))).decode()
def aes_dec(s):
    d = base64.b64decode(s)
    m = pyaes.AESModeOfOperationCBC(AES_KEY, iv=AES_IV)
    return unpad(b"".join(m.decrypt(d[i:i+16]) for i in range(0, len(d), 16))).decode()

def door_api(endpoint, params=None, method="POST"):
    e = aes_enc(json.dumps(params or {}, ensure_ascii=False))
    url = f"{DOOR_API}/{endpoint}"
    h = {"zhangmenWebappToken": JWT, "Content-Type": "application/x-www-form-urlencoded"}
    if method == "GET":
        url = f"{url}?str={urllib.parse.quote(e)}"
        req = urllib.request.Request(url, headers=h, method="GET")
    else:
        req = urllib.request.Request(url, data=e.encode(), headers=h, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(aes_dec(r.read().decode()))


# ============================================================
# SSH to phone
# ============================================================
def ssh_connect():
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(PHONE_IP, port=PHONE_SSH_PORT, username=PHONE_USER, password=PHONE_PASS, timeout=15)
    return c


def phone_take_photo(ssh):
    """Take photo on phone, return raw bytes."""
    path = f"{PHONE_HOME}/door_capture.jpg"
    stdin, stdout, stderr = ssh.exec_command(
        f"termux-camera-photo -c 1 {path} && base64 {path} && rm {path}",
        timeout=15
    )
    out = stdout.read().decode()
    err = stderr.read().decode()
    if err.strip() and "error" in err.lower():
        print(f"  Camera error: {err[:200]}")
        return None
    # Extract base64 (skip any non-base64 lines)
    lines = out.strip().split("\n")
    b64_lines = [l for l in lines if len(l) > 50 and not l.startswith("/")]
    b64 = "".join(b64_lines)
    if len(b64) < 100:
        print(f"  Photo failed (output too short: {len(out)} chars)")
        return None
    return base64.b64decode(b64)


# ============================================================
# Face recognition
# ============================================================
def load_known_faces():
    path = Path(FACES_FILE)
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    return {name: [np.array(e) for e in encs] for name, encs in data.items()}


def recognize_face(image_bytes):
    """Recognize face in image. Returns (name, confidence) or (None, 0)."""
    known = load_known_faces()
    if not known:
        return None, 0, "No registered faces!"

    img = face_recognition.load_image_file(BytesIO(image_bytes))
    locs = face_recognition.face_locations(img)

    if len(locs) == 0:
        return None, 0, "No face detected"
    if len(locs) > 1:
        return None, 0, f"Multiple faces ({len(locs)})"

    encoding = face_recognition.face_encodings(img, locs)[0]

    best_name, best_dist = None, float("inf")
    for name, encodings in known.items():
        dists = face_recognition.face_distance(encodings, encoding)
        min_d = float(min(dists))
        if min_d < best_dist and min_d < TOLERANCE:
            best_dist, best_name = min_d, name

    if best_name:
        conf = max(0, 1 - best_dist / TOLERANCE)
        return best_name, conf, "OK"
    return None, 0, f"No match (best distance: {best_dist:.3f})"


# ============================================================
# Main
# ============================================================
def main():
    print("=" * 50)
    print("  Face Entry System")
    print("=" * 50)

    # 1. Connect to phone
    print("\n[1] Connecting to phone...")
    try:
        ssh = ssh_connect()
        print(f"  Connected to {PHONE_IP}")
    except Exception as e:
        print(f"  SSH failed: {e}")
        return

    try:
        # 2. Take photo
        print("\n[2] Taking photo...")
        print("  Look at the camera!")
        photo = phone_take_photo(ssh)
        if not photo:
            print("  Failed to capture photo!")
            return
        print(f"  Photo captured ({len(photo)} bytes)")

        # 3. Face recognition
        print("\n[3] Face recognition...")
        name, conf, msg = recognize_face(photo)
        print(f"  {msg}")

        if name:
            print(f"  *** MATCH: {name} (confidence: {conf:.1%}) ***")

            # 4. Open door
            print("\n[4] Opening door...")
            r = door_api("doors", method="GET")
            if r.get("result") != 0:
                print(f"  Failed: {r.get('message')}")
                return

            d = r["data"][0]
            print(f"  Door: {d['doorInfo']}")
            rr = door_api("remote-door-open", {"doorCode": d["code"]})
            if rr.get("result") == 0:
                print(f"  *** WELCOME {name}! Door opened! ***")
                # Save entry record
                with open("entry_log.txt", "a") as f:
                    import datetime
                    f.write(f"{datetime.datetime.now()} - {name} (conf={conf:.2f})\n")
            else:
                print(f"  Failed: {rr.get('message')}")
        else:
            print("  *** ACCESS DENIED ***")

    finally:
        ssh.close()

    print("\nDone.")


if __name__ == "__main__":
    main()
