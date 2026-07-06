"""Debug face recognition: show ALL distances."""
import face_recognition, cv2, numpy as np, json, sys
from pathlib import Path

FACES_FILE = "faces.json"

# 1. Load faces
path = Path(FACES_FILE)
if not path.exists():
    print("ERROR: faces.json not found! Run register_face.py first.")
    sys.exit(1)

with open(path, "r", encoding="utf-8") as f:
    data = json.load(f)

print(f"Loaded {len(data)} person(s): {list(data.keys())}")
for name, encs in data.items():
    print(f"  {name}: {len(encs)} encoding(s)")

# 2. Capture
cap = cv2.VideoCapture(0)
print("\nLook at camera, press SPACE to test...")
while True:
    ret, frame = cap.read()
    cv2.imshow("Debug", cv2.flip(frame, 1))
    if cv2.waitKey(50) & 0xFF == 32:
        break

# 3. Encode live face
rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
locs = face_recognition.face_locations(rgb)
print(f"\nFaces detected in photo: {len(locs)}")

if not locs:
    print("NO FACE FOUND! Check camera/lighting.")
    cap.release(); cv2.destroyAllWindows(); sys.exit(1)

live_enc = face_recognition.face_encodings(rgb, locs)[0]

# 4. Compare against ALL stored encodings
print("\nDistance to each stored encoding:")
print("-" * 55)
all_dists = []
for name, encodings in data.items():
    for i, stored in enumerate(encodings):
        dist = float(face_recognition.face_distance([np.array(stored)], live_enc)[0])
        all_dists.append((name, i, dist))
        flag = "<<< MATCH" if dist < 0.5 else ("<-- LOOSE" if dist < 0.6 else "")
        print(f"  {name}[{i}]: distance = {dist:.4f}  {flag}")

print("-" * 55)
all_dists.sort(key=lambda x: x[2])
best = all_dists[0]
print(f"\nBest match: {best[0]}[{best[1]}] = {best[2]:.4f}")

if best[2] < 0.4:
    print("RESULT: Excellent match!")
elif best[2] < 0.5:
    print("RESULT: Good match (TOLERANCE=0.5 works)")
elif best[2] < 0.6:
    print("RESULT: Loose match (need TOLERANCE >= 0.6)")
elif best[2] < 0.7:
    print("RESULT: Very loose (need TOLERANCE >= 0.7)")
else:
    print("RESULT: NO MATCH - something is wrong!")
    print("Try re-registering with: python register_face.py <name> --count 10")

cap.release()
cv2.destroyAllWindows()
