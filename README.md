# ZWUremotedoor - 寝室人脸识别门禁系统

> 40 元成本 | ESP32-CAM + 红外传感器 | 刷脸自动开门 | 不需要 PC 常开

## 目录

- [硬件购买](#硬件购买)
- [系统架构](#系统架构)
- [接线教程](#接线教程)
- [软件环境搭建](#软件环境搭建)
- [ESP32 固件配置与烧录](#esp32-固件配置与烧录)
- [手机中继配置](#手机中继配置)
- [人脸注册](#人脸注册)
- [安装与调试](#安装与调试)
- [故障排除](#故障排除)

---

## 硬件购买

### 淘宝购物清单

| # | 商品 | 搜索关键词 | 价格 | 购买要点 |
|---|------|-----------|------|---------|
| 1 | **ESP32-CAM-MB** | `ESP32-CAM OV2640 带底座` | ~35¥ | 选**带 CH340 烧录底座**的套装，别买裸板 |
| 2 | **HC-SR501** | `HC-SR501 人体红外 绿板` | ~3¥ | 选**绿板**，蓝板只是颜色不同贵 30% |
| 3 | 母对母杜邦线 | `杜邦线 母对母` | ~3¥ | 10 根够用，买 20cm 长度 |
| 4 | MicroUSB 线 | 手机充电线 | 自备 | 5V 供电，安卓旧线即可 |

> **总计约 41¥**。摄像头选 OV2640 即可（200W 像素），OV3660 更便宜就直接买。

### 硬件实物参考

**ESP32-CAM-MB（带底座）：**

![ESP32-CAM](https://randomnerdtutorials.com/wp-content/uploads/2020/03/ESP32-CAM-pinout-768x454.png)

正面是 ESP32 芯片 + OV2640 摄像头 + MicroSD 卡槽，背面是 PCB 天线。**MB 底座**上有 CH340G 烧录芯片和 MicroUSB 口，直接 USB 插电脑就能烧程序，不需要额外买下载器。

**HC-SR501 红外传感器：**

<img src="https://components101.com/sites/default/files/component_pin/HC-SR501-Pinout_0.png" width="220">

三个引脚：VCC（电源）、GND（地）、OUT（信号）。背面两个橙色电位器——左调延时、右调灵敏度。

> 硬件图片来源: [Random Nerd Tutorials](https://randomnerdtutorials.com/esp32-cam-camera-pin-gpios/) · [Components101](https://components101.com/sensors/hc-sr501-pir-sensor)

---

## 系统架构

```
                        WiFi 热点 (WiFi共享)
  ┌─────────────┐    ◄──────────────────►    ┌──────────────┐
  │  ESP32-CAM   │                            │  安卓手机      │
  │  (门口)       │    开门指令: GET /open       │  (寝室里)      │
  │              │                            │               │
  │  IR传感器     │                            │  WiFi连校园网   │
  │  摄像头拍照   │                            │  Termux中继    │
  │  本地人脸识别  │                            │  relay_server │
  └─────────────┘                            └───────┬───────┘
                                                     │
                                                     │ AES加密API
                                                     ▼
                                            ┌──────────────┐
                                            │  门禁控制器    │
                                            │ 172.18.1.70   │
                                            │  :18080       │
                                            └──────────────┘
```

**工作流程：**

1. HC-SR501 红外检测到有人停留 > 1 秒 → ESP32 唤醒摄像头
2. 持续 10 秒拍照，运行 ESP-WHO 人脸检测 + 识别
3. 识别成功 → WiFi 发 `GET /open` 给手机中继服务器
4. 手机中继收到请求 → AES 加密 → HTTP POST 到门禁 API
5. 门打开 → ESP32 进入冷却，红外重置

**为什么用手机中继？**

校园网需要网页认证（Captive Portal），ESP32 无法自动登录。用手机开热点（WiFi 共享），手机同时连校园网 + 给 ESP32 提供 WiFi，Termux 里的 relay_server.py 转发开门请求。

---

## 接线教程

只有 3 根线：

```
HC-SR501 (传感器)              ESP32-CAM (摄像头)
  ┌──────────────┐              ┌──────────────┐
  │ VCC  ────────├─────────────→│ 5V           │
  │ GND  ────────├─────────────→│ GND          │
  │ OUT  ────────├─────────────→│ GPIO16       │
  └──────────────┘              │              │
                                │ MicroUSB ───→ 手机充电器(5V)
                                └──────────────┘
```

> ⚠️ ESP32-CAM 用 **5V** 供电，不要接 3.3V，会供电不足导致拍照重启。

### HC-SR501 电位器调整

传感器背面有两个橙色旋钮：

| 旋钮 | 位置 | 调到 | 作用 |
|------|------|------|------|
| **左（延时）** | 标有 TIME | **逆时针到底** | 检测到人后输出高电平 ~2 秒 |
| **右（灵敏度）** | 标有 SENS | **顺时针到底** | 探测距离最大 ~7 米 |

### 烧录接线（仅首次烧程序时需要）

ESP32-CAM-MB 底座自带 USB 口，直接 MicroUSB 线连电脑。裸板才需要 FT232RL 下载器。

---

## 软件环境搭建

### 方式一：Arduino IDE（推荐新手）

**1. 安装 Arduino IDE**

从 [arduino.cc](https://www.arduino.cc/en/software) 下载安装。

**2. 安装 ESP32 开发板包**

打开 Arduino IDE → 文件 → 首选项 → 附加开发板管理器网址，填入：

```
https://espressif.github.io/arduino-esp32/package_esp32_index.json
```

然后 工具 → 开发板 → 开发板管理器 → 搜索 `esp32` → 安装 **"esp32 by Espressif Systems"**（版本 2.x 以上）

**3. 安装 ESP-WHO 库**

```bash
cd ~/Documents/Arduino/libraries/
git clone https://github.com/espressif/esp-who.git
```

或者直接下载 ZIP 解压到 libraries 文件夹。

**4. 安装 ArduinoJson 库**

工具 → 管理库 → 搜索 `ArduinoJson` → 安装 **7.x 版本**（bblanchon 出品）。

**5. 选择开发板**

工具 → 开发板 → ESP32 Arduino → **AI Thinker ESP32-CAM**

关键配置：
- Flash Size: **4MB (32Mb)**
- Partition Scheme: **Huge APP (3MB No OTA/1MB SPIFFS)**
- Upload Speed: **460800**
- PSRAM: **Enabled**

### 方式二：PlatformIO（推荐进阶）

```bash
pip install platformio
cd esp32_firmware
pio run -t upload
```

`platformio.ini` 已经配置好，无需手动设置。

---

## ESP32 固件配置与烧录

### 1. 修改配置文件

打开 `esp32_firmware/config.h`，只需要改 3 行：

```cpp
// WiFi 配置（手机热点）
#define WIFI_SSID     "你的手机热点名"      // ← 改这里
#define WIFI_PASSWORD "手机热点密码"        // ← 改这里

// JWT Token（从门禁系统网页获取）
#define JWT_TOKEN "YOUR_JWT_TOKEN_HERE"   // ← 改这里
```

### 2. 连接 ESP32 到电脑

- ESP32-CAM-MB：直接用 MicroUSB 线连电脑
- 裸 ESP32-CAM：FT232RL 接线(3.3V-GND-TX-RX)，GPIO0 接 GND 进烧录模式

### 3. 烧录

Arduino IDE 中点击 **→ 上传**（箭头按钮）。

首次烧录如果失败：
1. 按住 ESP32-CAM 上的 **IO0 按钮**
2. 按一下 **RST 按钮**（复位）
3. 松开 IO0
4. 再点上传

烧录成功后，打开串口监视器（波特率 115200），会看到：

```
========================================
  DoorCam - ESP32 Face Entry System
========================================
[WiFi] Connecting to DoorAP..
[WiFi] Connected! IP: 192.168.137.42
[CAM] Initialized (320x240 JPEG)
[FACE] Engine ready. 0 face(s) enrolled.
[MAIN] System ready! Waiting for IR trigger on GPIO16...
```

### 4. 验证中继连接

ESP32 连上 WiFi 后，在电脑浏览器测试（ESP32 XX.XX.XX.XX 替换为串口显示的 IP）：

```
http://192.168.137.XX:80/ping
```

返回 `{"status":"ok"}` 说明 ESP32 Web 服务正常。

---

## 手机中继配置

### 1. 安装 Termux（F-Droid 版）

从 [F-Droid](https://f-droid.org/packages/com.termux/) 下载 Termux（不要用 Google Play 版，太旧）。

### 2. 安装 Python 依赖

```bash
pkg update && pkg upgrade -y
pkg install python -y
pip install pyaes
```

### 3. 获取中继脚本

将本项目 `pc_tools/relay_server.py` 传到手机，或者在 Termux 里直接用下面命令创建：

```bash
cat > ~/relay.py << 'EOF'
import json, base64, urllib.request, urllib.parse, pyaes
import http.server, socketserver, time

DOOR_API = "http://172.18.1.70:18080/api/mobile"
AES_KEY = b"abcdef0123456789"
AES_IV = b"abcdef0123456789"
JWT = "YOUR_JWT_TOKEN_HERE"  # ← 替换成你的真实 token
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
                print(f"{time.strftime('%H:%M:%S')} Door: {'OPENED' if ok else 'FAIL'}")
                self._json({"success": ok, "message": rr.get("message", "")})
            except Exception as e: self._json({"success": False, "message": str(e)})
        elif self.path == "/ping": self._json({"status": "ok"})
        else: self._json({"error": "not found"}, 404)

socketserver.ThreadingTCPServer.allow_reuse_address = True
srv = socketserver.ThreadingTCPServer(("0.0.0.0", PORT), H)
print(f"Relay server on port {PORT}")
srv.serve_forever()
EOF
```

### 4. 启动中继

```bash
python3 ~/relay.py
```

看到 `Relay server on port 8766` 表示启动成功。

### 5. 测试中继

手机浏览器打开 `http://localhost:8766/ping`，返回 `{"status":"ok"}` 即正常。

---

## 人脸注册

### 方法一：通过 ESP32 Web 界面（推荐）

1. ESP32 上电后，如果连不上 WiFi，会自动进入 **AP 模式**（蓝色 LED 快闪）
2. 手机 WiFi 连 `DoorCam-Setup`（密码 `12345678`）
3. 浏览器打开 `http://192.168.4.1`
4. 可以看到实时摄像头画面和「注册人脸」按钮
5. 输入姓名 → 点注册 → ESP32 自动拍 3 张 → 特征存入 ESP32 闪存
6. 注册完成 → 长按 ESP32 RST 按钮重启 → 自动进入正常工作模式

### 方法二：通过 PC 摄像头注册（备选）

如果 ESP-WHO 人脸模型有问题，可以先在 PC 上测试人脸识别效果：

```bash
# PC 摄像头注册人脸（5-10 张不同角度）
python register_face.py 你的名字 --count 10

# PC 摄像头刷脸开门（按空格键）
python face_open_door.py
```

---

## 安装与调试

### 1. 安装到门口

- ESP32-CAM 用双面胶或支架固定在人脸高度（**约 1.5m**）
- HC-SR501 传感器朝向门口走廊
- MicroUSB 线接手机充电器（5V 1A 以上）
- 确认 ESP32 蓝灯慢闪（待机中）

### 2. 自检步骤

| 步骤 | 操作 | 预期结果 |
|------|------|---------|
| 1 | ESP32 上电 | 蓝灯慢闪，串口打印 `System ready` |
| 2 | 手在 IR 前晃动 | 串口打印 `IR triggered!` |
| 3 | 脸正对摄像头 | 串口打印 `Detected 1 face(s)` |
| 4 | 已注册脸 | 串口打印 `MATCHED: ID 1!` → 自动开门 |
| 5 | 未注册脸 | 串口打印 `No match found` → 蓝灯长闪 |

### 3. 灵敏度调优

如果红外不触发：
- HC-SR501 灵敏度旋钮**顺时针增加**
- 传感器透镜朝门口方向
- 不要对着窗户/空调（热源干扰）

如果人脸识别率低：
- 重新注册，不同角度各拍 1 张（正面、微左侧、微右侧）
- 白天和晚上各注册 1 组
- 确保门口有基本照明（ESP32 无夜视）

---

## 故障排除

| 现象 | 原因 | 解决 |
|------|------|------|
| ESP32 反复重启 | 供电不足 | 用 5V 2A 充电器，不要用电脑 USB 口 |
| 摄像头拍照花屏 | 排线松动 | 按压摄像头排线，确保卡紧 |
| 连不上手机热点 | 热点名/密码错误 | 检查 config.h 中 WiFi 名称拼写 |
| 连上热点但开不了门 | 手机中继未启动 | 手机 Termux 中运行 `python3 ~/relay.py` |
| 开门返回 FAIL | JWT Token 过期 | 重新获取 token，更新 relay.py 和 config.h |
| 红外一直触发 | 环境有热源 | 调低灵敏度，避开空调/窗户 |
| 人脸检测不到 | 光线太暗 | 加 LED 补光灯 |
| LED 不亮 | GPIO 引脚配置不对 | ESP32-S3 的 LED 是 GPIO48，ESP32-CAM 是 GPIO33/4 |

---

## 项目文件结构

```
ZWUremotedoor/
├── esp32_firmware/                 # 🔥 ESP32-CAM 固件（核心）
│   ├── esp32_doorcam.ino           #   主程序入口
│   ├── config.h                    #   WiFi/API/引脚配置 ★需修改
│   ├── camera.h                    #   摄像头驱动 (OV2640/OV3660)
│   ├── crypto.h                    #   AES-128-CBC 加密 (mbedtls)
│   ├── door_api.h                  #   门禁 API 客户端 / 中继模式
│   ├── face_engine.h               #   ESP-WHO 人脸检测+识别
│   ├── web_interface.h             #   Web 管理界面 (人脸注册)
│   ├── platformio.ini              #   PlatformIO 编译配置
│   └── README.md                   #   烧录说明
├── pc_tools/                       # 🛠 辅助工具
│   ├── relay_server.py             #   手机 Termux 中继服务器
│   └── manage_esp32.py             #   ESP32 PC 端管理工具
├── pc_server/                      # 💻 PC 人脸识别 (可选)
│   ├── main.py                     #   FastAPI 门禁服务端
│   ├── face_engine.py              #   dlib 人脸识别引擎
│   └── door_client.py              #   门禁 API 客户端
├── open_door.py                    # 命令行直接开门
├── face_open_door.py               # PC 摄像头刷脸开门
├── register_face.py                # PC 摄像头注册人脸
├── debug_face.py                   # 人脸识别诊断工具
└── README.md                       # 本文件
```

## 安全

- JWT Token 和 AES 密钥不应上传到公开仓库
- 已替换为 `YOUR_JWT_TOKEN_HERE` 占位符
- 实际使用时填入真实值

## License

MIT
