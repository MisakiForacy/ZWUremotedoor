"""
Remote Door Open - Final Version
Directly calls the door API with AES encryption.

Usage: python open_door.py
"""
import json
import base64
import urllib.request
import urllib.parse
import pyaes

API_BASE = "http://172.18.1.70:18080/api/mobile"
AES_KEY = b"abcdef0123456789"
AES_IV = b"abcdef0123456789"
JWT = "eyJhbGciOiJIUzI1NiJ9.eyJqdGkiOiJ3eDM0ZDg1ZDJkMGFhNTdmOGUiLCJpYXQiOjE3ODI3MjU2MDksInN1YiI6IjIwMjMwMTM5OTAiLCJleHAiOjE3ODUzMTc2MDl9.hdFHslyb32MB_jyweXq7h9FlablM3AuSFzTWTRzuSQ8"


def pad(d, s=16):
    return d + bytes([s - len(d) % s] * (s - len(d) % s))


def unpad(d):
    return d[:-d[-1]] if 0 < d[-1] <= 16 else d


def aes_encrypt(plaintext: str) -> str:
    data = pad(plaintext.encode())
    mode = pyaes.AESModeOfOperationCBC(AES_KEY, iv=AES_IV)
    return base64.b64encode(
        b"".join(mode.encrypt(data[i:i+16]) for i in range(0, len(data), 16))
    ).decode()


def aes_decrypt(ciphertext_b64: str) -> str:
    data = base64.b64decode(ciphertext_b64)
    mode = pyaes.AESModeOfOperationCBC(AES_KEY, iv=AES_IV)
    return unpad(
        b"".join(mode.decrypt(data[i:i+16]) for i in range(0, len(data), 16))
    ).decode()


def api(endpoint: str, params=None, method="POST") -> dict:
    """Call the encrypted door API."""
    encrypted = aes_encrypt(json.dumps(params or {}, ensure_ascii=False))
    url = f"{API_BASE}/{endpoint}"
    headers = {
        "zhangmenWebappToken": JWT,
        "Content-Type": "application/x-www-form-urlencoded",
    }
    if method == "GET":
        url = f"{url}?str={urllib.parse.quote(encrypted)}"
        req = urllib.request.Request(url, headers=headers, method="GET")
    else:
        req = urllib.request.Request(url, data=encrypted.encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(aes_decrypt(r.read().decode()))


def main():
    print("=" * 50)
    print("Remote Door Open")
    print("=" * 50)

    # Get door list
    print("\nGetting door list...")
    result = api("doors", method="GET")
    if result.get("result") != 0:
        print(f"Failed: {result.get('message')}")
        return

    doors = result.get("data", [])
    if not doors:
        print("No doors found!")
        return

    # Show all doors
    for i, d in enumerate(doors):
        print(f"  [{i+1}] {d['doorInfo']}")
        print(f"      code={d['code']}, battery={d.get('battery','?')}%")

    # Open the first door
    door = doors[0]
    code = door["code"]
    name = door["doorInfo"]

    print(f"\nOpening: {name}")
    result = api("remote-door-open", {"doorCode": code})

    if result.get("result") == 0:
        print(f"\n*** DOOR OPENED! ***")
        print(f"Message: {result.get('message')}")
    else:
        print(f"Failed: {result.get('message')}")


if __name__ == "__main__":
    main()
