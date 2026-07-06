#!/usr/bin/env python3
"""
ESP32 DoorCam 管理工具
  1. 查找并管理已注册人脸
  2. 测试门禁 API
  3. 远程开门

用法:
  python manage_esp32.py list              # 列出已注册人脸
  python manage_esp32.py delete <id>       # 删除
  python manage_esp32.py test              # 测试 API 连通性
  python manage_esp32.py open              # 直接开门
  python manage_esp32.py status            # 查看 ESP32 状态
"""

import json, base64, urllib.request, urllib.parse, sys, pyaes

# ============================================================
ESP32_IP = "192.168.4.1"  # AP 模式默认; 连校园WiFi后改成实际IP
ESP32_PORT = 80

DOOR_API = "http://172.18.1.70:18080/api/mobile"
AES_KEY = b"abcdef0123456789"
AES_IV = b"abcdef0123456789"
JWT = "eyJhbGciOiJIUzI1NiJ9.eyJqdGkiOiJ3eDM0ZDg1ZDJkMGFhNTdmOGUiLCJpYXQiOjE3ODI3MjU2MDksInN1YiI6IjIwMjMwMTM5OTAiLCJleHAiOjE3ODUzMTc2MDl9.hdFHslyb32MB_jyweXq7h9FlablM3AuSFzTWTRzuSQ8"
# ============================================================


def http_get(endpoint, host=None):
    """GET request to ESP32 or door API"""
    if host is None:
        host = f"http://{ESP32_IP}:{ESP32_PORT}"
    url = f"{host}{endpoint}"
    with urllib.request.urlopen(url, timeout=5) as r:
        return json.loads(r.read().decode())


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


def cmd_list():
    """列出 ESP32 上注册的人脸"""
    try:
        data = http_get("/list")
        faces = data.get("faces", [])
        if not faces:
            print("暂无注册人脸")
        else:
            print(f"{'ID':>4}  {'名称':<15}")
            print("-" * 25)
            for f in faces:
                print(f"{f['id']:>4}  {f['name']:<15}")
    except Exception as e:
        print(f"无法连接 ESP32 ({ESP32_IP}): {e}")
        print("请确认 ESP32 已开机且在同一网络")


def cmd_delete(face_id):
    """删除指定 ID 的人脸"""
    try:
        data = http_get(f"/delete?id={face_id}")
        print(data.get("message", str(data)))
    except Exception as e:
        print(f"错误: {e}")


def cmd_test():
    """测试门禁 API 连通性"""
    print("测试门禁 API...")
    try:
        result = door_api("doors", method="GET")
        if result.get("result") == 0:
            doors = result.get("data", [])
            if doors:
                d = doors[0]
                print(f"  ✅ API 正常")
                print(f"  门锁: {d['doorInfo']}")
                print(f"  电量: {d.get('battery', '?')}%")
                print(f"  状态: {'在线' if d.get('workStatus') == 1 else '可开门'}")
            else:
                print("  ⚠️ 未找到门锁")
        else:
            print(f"  ❌ API 错误: {result.get('message')}")
    except Exception as e:
        print(f"  ❌ 连接失败: {e}")


def cmd_open():
    """直接远程开门"""
    print("开门中...")
    try:
        result = door_api("doors", method="GET")
        if result.get("result") != 0:
            print(f"获取门锁失败: {result.get('message')}")
            return
        door = result["data"][0]
        code = door["code"]
        name = door["doorInfo"]

        result = door_api("remote-door-open", {"doorCode": code})
        if result.get("result") == 0:
            print(f"  ✅ 门已打开！({name})")
        else:
            print(f"  ❌ 开门失败: {result.get('message')}")
    except Exception as e:
        print(f"  ❌ 错误: {e}")


def cmd_status():
    """查看 ESP32 状态"""
    try:
        data = http_get("/status")
        print(f"已注册人脸: {data.get('faces', '?')}")
        print(f"空闲内存:   {data.get('free_heap', 0) / 1024:.0f} KB")
        print(f"WiFi 信号:  {data.get('wifi_rssi', '?')} dBm")
    except Exception as e:
        print(f"无法连接: {e}")


def main():
    if len(sys.argv) < 2:
        print("用法:")
        print("  python manage_esp32.py list    列出注册人脸")
        print("  python manage_esp32.py delete <id>  删除人脸")
        print("  python manage_esp32.py test    测试门禁API")
        print("  python manage_esp32.py open    远程开门")
        print("  python manage_esp32.py status  查看状态")
        return

    cmd = sys.argv[1]

    if cmd == "list":
        cmd_list()
    elif cmd == "delete" and len(sys.argv) > 2:
        cmd_delete(sys.argv[2])
    elif cmd == "test":
        cmd_test()
    elif cmd == "open":
        cmd_open()
    elif cmd == "status":
        cmd_status()
    else:
        print(f"未知命令: {cmd}")


if __name__ == "__main__":
    main()
