# ZWUremotedoor - 寝室人脸识别门禁系统

> 40 元成本，ESP32-CAM + 红外传感器，刷脸自动开门

## 硬件清单

| 物料 | 图片 | 价格 |
|------|------|------|
| **ESP32-CAM-MB** (OV2640/OV3660 + CH340底座) | ![ESP32-CAM](https://randomnerdtutorials.com/wp-content/uploads/2020/03/ESP32-CAM-pinout-768x454.png) | ~35¥ |
| **HC-SR501** 人体红外传感器 (绿板) | <img src="https://components101.com/sites/default/files/component_pin/HC-SR501-Pinout_0.png" width="200"> | ~3¥ |
| 母对母杜邦线 × 3 | — | ~3¥ |
| MicroUSB 供电线 | — | 自备 |
| **总计** | | **~41¥** |

> 图片来源: [Random Nerd Tutorials](https://randomnerdtutorials.com/esp32-cam-camera-pin-gpios/) | [Components101](https://components101.com/sensors/hc-sr501-pir-sensor)

## 系统架构

```
┌─────────────┐    WiFi热点     ┌──────────────┐    校园网     ┌──────────────┐
│  ESP32-CAM   │◄──────────────►│  安卓手机      │◄────────────►│  门禁控制器    │
│  (门口摄像头) │   开门指令 /open │  (Termux中继)  │   AES加密API  │  172.18.1.70  │
│              │                │               │               │  :18080       │
│  IR传感器     │                │ relay_server.py│              │               │
│  人脸检测     │                │               │               │               │
│  人脸识别     │                │               │               │               │
└─────────────┘                └──────────────┘               └──────────────┘
```

## 接线图

```
HC-SR501                  ESP32-CAM
  ┌─────┐                 ┌──────────┐
  │ VCC ├────────────────→│ 5V        │
  │ GND ├────────────────→│ GND       │
  │ OUT ├────────────────→│ GPIO13    │
  └─────┘                 │           │
                          │ MicroUSB  │──→ 5V 供电
                          └──────────┘
```

HC-SR501 背面有两个电位器：
- **左（延时）**：逆时针旋到底（最短延时 ~2s）
- **右（灵敏度）**：顺时针旋到底（最高灵敏度 ~7m）

## 快速开始

### 1. 手机配置（中继服务器）

手机连校园 WiFi → 开热点（WiFi 共享）→ Termux 中运行：

```bash
# 安装 Termux 依赖
pip install pyaes

# 创建中继服务脚本
cat > ~/relay_server.py << 'EOF'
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

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _json(self, d, code=200):
        b = json.dumps(d, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/open":
            try:
                r = door_api("doors", method="GET")
                if r.get("result") != 0: return self._json({"success": False, "message": r.get("message")})
                d = r["data"][0]
                rr = door_api("remote-door-open", {"doorCode": d["code"]})
                ok = rr.get("result") == 0
                print(f"{time.strftime('%H:%M:%S')} Open: {'OK' if ok else 'FAIL'}")
                self._json({"success": ok, "message": rr.get("message", "")})
            except Exception as e: self._json({"success": False, "message": str(e)})
        elif self.path == "/ping": self._json({"status": "ok"})
        else: self._json({"error": "not found"}, 404)

socketserver.ThreadingTCPServer.allow_reuse_address = True
srv = socketserver.ThreadingTCPServer(("0.0.0.0", PORT), H)
print(f"Relay on port {PORT}")
srv.serve_forever()
EOF

# 启动
python3 ~/relay_server.py
```

### 2. ESP32 固件烧录

1. 下载本项目 `esp32_firmware/` 全部文件
2. 打开 `config.h`，修改 WiFi：
```cpp
#define WIFI_SSID     "你的手机热点名"
#define WIFI_PASSWORD "热点密码"
```
3. **Arduino IDE 烧录**：
   - 安装 ESP32 开发板包 → 选 `AI Thinker ESP32-CAM`
   - Flash Size: `4MB`，Partition: `Huge APP`
   - 按住 GPIO0 → 上电 → 松开 → 点 Upload
4. **PlatformIO**：
```bash
cd esp32_firmware
pio run -t upload
```

### 3. 注册人脸

1. ESP32 上电后，手机连 `DoorCam-Setup` WiFi（密码 12345678）
2. 浏览器打开 `192.168.4.1`
3. 点「注册人脸」→ 输入姓名 → ESP32 自动拍 3 张
4. 注册完成后，ESP32 自动切换回正常工作模式

### 4. 安装到门口

- ESP32-CAM 装在人脸高度（约 1.5m）
- IR 传感器朝向门口方向
- MicroUSB 接 5V 供电（手机充电器即可）
- 站在门前 → 红外触发 → 摄像头启动 → 刷脸开门

## 项目文件说明

```
ZWUremotedoor/
├── esp32_firmware/          # ESP32-CAM 固件
│   ├── esp32_doorcam.ino    # 主程序
│   ├── config.h             # WiFi/API/引脚配置（需修改）
│   ├── camera.h             # 摄像头驱动
│   ├── crypto.h             # AES-128-CBC 加密
│   ├── door_api.h           # 门禁 API / 中继客户端
│   ├── face_engine.h        # ESP-WHO 人脸识别
│   └── web_interface.h      # Web 人脸注册界面
├── pc_tools/                # PC 端工具
│   ├── relay_server.py      # 手机中继服务器
│   └── manage_esp32.py      # ESP32 管理工具
├── pc_server/               # PC 人脸识别服务端（可选）
│   ├── main.py              # FastAPI 服务器
│   ├── face_engine.py       # dlib 人脸识别
│   └── door_client.py       # 门禁 API 客户端
├── register_face.py         # PC 摄像头人脸注册
├── face_open_door.py        # PC 摄像头刷脸开门
├── open_door.py             # 命令行直接开门
├── debug_face.py            # 人脸识别诊断工具
└── README.md
```

## LED 状态说明

| LED 闪烁 | 含义 |
|----------|------|
| 快闪 (200ms) | AP 配置模式 |
| 慢闪 (2s) | 待机中，等待红外触发 |
| 双闪 | 检测到人脸 |
| 三闪 | 识别成功，已开门 |
| 长闪 | 人脸未识别 |

## 故障排除

| 问题 | 解决 |
|------|------|
| 摄像头不工作 | 5V 供电至少 1A，检查 MicroUSB 线 |
| 人脸检测不到 | 加 LED 补光，距离 0.5-1m |
| 识别率低 | 重新注册 3 张不同角度和光线的照片 |
| 开不了门 | 手机中继是否在运行？ `python3 ~/relay_server.py` |
| JWT 过期 | 更新 `relay_server.py` 中的 `JWT` 变量 |
| 红外不触发 | 调 HC-SR501 灵敏度旋钮，逆时针增加 |

## 安全提示

- 手机热点设置强密码
- 定期更新 JWT Token
- 人脸特征只存向量，不存原图

## License

MIT
