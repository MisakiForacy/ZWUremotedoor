"""
模拟 ESP32 → 手机中继 → 门禁 API 全链路
本地同时跑中继和模拟请求
"""
import json, base64, urllib.request, urllib.parse, pyaes
import http.server, socketserver, threading, time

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
    def _json(self, d, code=200):
        b = json.dumps(d, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/open":
            print(f"\n{'='*40}")
            print(f"[PC 收到] ESP32 发来开门请求！")
            try:
                print("[中继] 查询门锁列表...")
                r = door_api("doors", method="GET")
                if r.get("result") != 0:
                    print(f"[中继] 门锁查询失败: {r.get('message')}")
                    return self._json({"success": False, "message": r.get("message")})
                d = r["data"][0]
                print(f"[中继] 门锁: {d['doorInfo']} (电池: {d.get('battery')}%)")
                print(f"[中继] 发送开门指令...")
                rr = door_api("remote-door-open", {"doorCode": d["code"]})
                ok = rr.get("result") == 0
                print(f"[中继] 结果: {'✅ 门已打开！' if ok else '❌ 失败: ' + rr.get('message', '')}")
                print(f"{'='*40}\n")
                self._json({"success": ok, "message": rr.get("message", "")})
            except Exception as e:
                print(f"[中继] 错误: {e}")
                self._json({"success": False, "message": str(e)})
        elif self.path == "/ping":
            self._json({"status": "ok"})
        else:
            self._json({"error": "not found"}, 404)

print("=" * 50)
print("  ESP32 → 中继 → 门禁 API  全链路模拟")
print("=" * 50)

# 启动中继
srv = socketserver.ThreadingTCPServer(("0.0.0.0", PORT), RelayHandler)
srv.daemon_threads = True
t = threading.Thread(target=srv.serve_forever)
t.daemon = True
t.start()
print(f"[中继] 已启动: http://localhost:{PORT}")
print(f"[中继] 端点: /ping  /open")
time.sleep(0.5)

# 模拟 ESP32 发请求
print("\n[ESP32 模拟] IR 触发 → 人脸识别成功 → 发送开门指令...")
print(f"[ESP32 模拟] GET http://localhost:{PORT}/open")

try:
    req = urllib.request.Request(f"http://localhost:{PORT}/open")
    with urllib.request.urlopen(req, timeout=10) as r:
        result = json.loads(r.read().decode())
    print(f"[ESP32 模拟] 收到响应: {json.dumps(result, ensure_ascii=False)}")
    if result.get("success"):
        print("\n*** 全链路测试通过！门已打开！***")
    else:
        print(f"\n*** 开门失败: {result.get('message')} ***")
except Exception as e:
    print(f"[ESP32 模拟] 请求失败: {e}")

srv.shutdown()
print("\n中继已关闭")
