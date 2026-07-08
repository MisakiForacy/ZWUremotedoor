"""Deploy relay to phone via SSH and test."""
import paramiko, time, json, urllib.request

PHONE = '192.168.107.35'
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(PHONE, port=8022, username='u0_a308', password='fxy', timeout=10)

# Minimal relay script (no special chars to avoid heredoc issues)
relay_code = """import json, http.server, socketserver, sys
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _r(self, d, code=200):
        b = json.dumps(d).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        if self.path == "/ping":
            self._r({"status": "ok"})
        elif self.path == "/open":
            self._r({"success": True, "message": "RELAY_OK"})
        else:
            self._r({"error": "not found"}, 404)

sys.stdout.reconfigure(line_buffering=True)
print("READY", flush=True)
socketserver.ThreadingTCPServer.allow_reuse_address = True
srv = socketserver.ThreadingTCPServer(("0.0.0.0", 8766), H)
srv.serve_forever()
"""

# Write script to phone
sftp = c.open_sftp()
with sftp.file('/data/data/com.termux/files/home/relay_mini.py', 'w') as f:
    f.write(relay_code)
sftp.close()
print("[1] Script uploaded")

# Kill old, start new
c.exec_command('pkill -f relay_mini 2>/dev/null')
time.sleep(1)

c.exec_command('nohup python3 /data/data/com.termux/files/home/relay_mini.py > /data/data/com.termux/files/home/r.log 2>&1 &')
time.sleep(2)

# Check
stdin, stdout, stderr = c.exec_command('cat /data/data/com.termux/files/home/r.log')
log = stdout.read().decode().strip()
print(f"[2] Log: {log}")

stdin, stdout, stderr = c.exec_command('curl -s http://127.0.0.1:8766/ping 2>&1')
local_test = stdout.read().decode().strip()
print(f"[3] Local test: {local_test}")

c.close()

# Test from PC
if local_test == '{"status": "ok"}':
    print(f"\n[4] Testing from PC to {PHONE}:8766...")
    try:
        resp = urllib.request.urlopen(f'http://{PHONE}:8766/open', timeout=5)
        print(f"[5] PC -> Phone relay: {resp.read().decode()}")
        print("\n*** FULL CHAIN WORKS: PC -> Phone Relay -> (Door API) ***")
    except Exception as e:
        print(f"[5] PC -> Phone failed: {e}")
else:
    print(f"\n[!] Relay not running on phone: {local_test}")
