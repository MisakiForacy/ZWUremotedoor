"""
PC 中继服务器 - ESP32 连 PC 热点后调用此服务开门
ESP32 只管人脸识别，识别成功 → HTTP 通知本服务 → PC 调门禁 API

Usage: python relay_server.py
"""
import json, base64, urllib.request, urllib.parse, pyaes
import http.server, socketserver, time

DOOR_API = "http://172.18.1.70:18080/api/mobile"
AES_KEY = b"abcdef0123456789"
AES_IV = b"abcdef0123456789"
JWT = "eyJhbGciOiJIUzI1NiJ9.eyJqdGkiOiJ3eDM0ZDg1ZDJkMGFhNTdmOGUiLCJpYXQiOjE3ODI3MjU2MDksInN1YiI6IjIwMjMwMTM5OTAiLCJleHAiOjE3ODUzMTc2MDl9.hdFHslyb32MB_jyweXq7h9FlablM3AuSFzTWTRzuSQ8"
PORT = 8766

def pad(d, s=16): return d + bytes([s - len(d) % s] * (s - len(d) % s))
def unpad(d): return d[:-d[-1]] if 0 < d[-1] <= 16 else d
def aes_enc(s):
    d = pad(s.encode()); m = pyaes.AESModeOfOperationCBC(AES_KEY, iv=AES_IV)
    return base64.b64encode(b"".join(m.encrypt(d[i:i+16]) for i in range(0, len(d), 16))).decode()
def aes_dec(s):
    d = base64.b64decode(s); m = pyaes.AESModeOfOperationCBC(AES_KEY, iv=AES_IV)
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


class RelayHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _json(self, data, code=200):
        b = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/open":
            try:
                r = door_api("doors", method="GET")
                if r.get("result") != 0:
                    return self._json({"success": False, "message": r.get("message")})
                d = r["data"][0]
                rr = door_api("remote-door-open", {"doorCode": d["code"]})
                ok = rr.get("result") == 0
                print(f"{time.strftime('%H:%M:%S')} 开门: {'OK' if ok else 'FAIL'} - {rr.get('message', '')}")
                self._json({"success": ok, "message": rr.get("message", "")})
            except Exception as e:
                self._json({"success": False, "message": str(e)})
        elif self.path == "/ping":
            self._json({"status": "ok"})
        else:
            self._json({"error": "not found"}, 404)


if __name__ == "__main__":
    import socket
    ip = socket.gethostbyname(socket.gethostname())
    print(f"Relay Server: http://{ip}:{PORT}")
    print("Endpoints: /open  /ping")
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    srv = socketserver.ThreadingTCPServer(("0.0.0.0", PORT), RelayHandler)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()
