# ZWU 寝室人脸识别门禁 - 从零搭建教程

> 40 元预算 | 无需焊接 | 不依赖 PC 常开 | 任何寝室通用

## 目录

1. [你需要买什么](#1-你需要买什么)
2. [给你的电脑装软件](#2-给你的电脑装软件)
3. [接线（3 根线）](#3-接线)
4. [烧录 ESP32 固件](#4-烧录-esp32-固件)
5. [手机端配置](#5-手机端配置)
6. [注册你的人脸](#6-注册你的人脸)
7. [安装到门口并测试](#7-安装到门口并测试)
8. [获取你的 JWT Token](#8-获取你的-jwt-token)
9. [故障排除](#9-故障排除)

---

## 1. 你需要买什么

### 淘宝购物清单（总计 ~45 元）

| 序号 | 商品 | 搜索关键词 | 价格 | 买几个 | 注意事项 |
|------|------|-----------|------|--------|---------|
| 1 | **ESP32-CAM-MB** | `ESP32-CAM OV2640 带底座` | ~35¥ | 1 | 必须带 CH340 烧录底座（MB 版） |
| 2 | **HC-SR501** | `HC-SR501 人体红外 绿板` | ~3¥ | 1 | 绿板就行，别买蓝板（贵 30% 一样） |
| 3 | 母对母杜邦线 | `杜邦线 母对母` | ~3¥ | 10 根 | 买 20cm 长度，别买公对母 |
| 4 | MicroUSB 数据线 | 安卓旧充电线 | 自备 | 1 | 能传数据+供电的 |
| 5 | 5V 充电头或充电宝 | 手机充电器 | 自备 | 1 | 门口供电用 |

> **问：没有 OV2640 有 OV3660 行不行？**
> 行，代码一样用。OV3660 更便宜就直接买。

> **问：门口没插座怎么办？**
> 买个 10000mAh 充电宝，ESP32 功耗很低，充一次用一周。

> **问：非要一次买齐啊？**
> 同一家店买齐省运费。总共不到 50 块。

### 实物长这样

**ESP32-CAM-MB（带底座版本）：**

![ESP32-CAM-MB](https://randomnerdtutorials.com/wp-content/uploads/2020/03/ESP32-CAM-pinout-768x454.png)

- 正面：ESP32 芯片 + OV2640 摄像头（银色小方块）+ MicroSD 卡槽
- 底座：CH340 烧录芯片 + MicroUSB 口（**有 USB 口才能烧程序**）

**HC-SR501 红外传感器（绿板）：**

<img src="https://components101.com/sites/default/files/component_pin/HC-SR501-Pinout_0.png" width="200">

- 三个引脚：VCC（电源正）、GND（地）、OUT（信号输出）
- 背面两个橙色旋钮：**左调延时、右调灵敏度**

---

## 2. 给你的电脑装软件

### 2.1 安装 Arduino IDE

从 [arduino.cc/en/software](https://www.arduino.cc/en/software) 下载安装，一直点下一步就行。

### 2.2 安装 ESP32 开发板包

打开 Arduino IDE → **文件** → **首选项** → **附加开发板管理器网址**，粘贴这一行：

```
https://espressif.github.io/arduino-esp32/package_esp32_index.json
```

然后 **工具** → **开发板** → **开发板管理器** → 搜索 `esp32` → 找到 "esp32 by Espressif Systems" → 安装。

（约需 5-10 分钟，取决于网络）

### 2.3 安装 ArduinoJson 库

**工具** → **管理库** → 搜索 `ArduinoJson` → 找到 bblanchon 出品的 → 安装 **7.x** 版本。

### 2.4 安装 ESP-WHO（人脸识别库）

**方法一（推荐）：GitHub 下载**

1. 打开 https://github.com/espressif/esp-who
2. 点 Code → Download ZIP
3. 解压到 `文档/Arduino/libraries/esp-who/`
   （Windows 路径：`C:\Users\你的用户名\Documents\Arduino\libraries\esp-who\`）

**方法二：Git 克隆**

```bash
cd ~/Documents/Arduino/libraries/
git clone https://github.com/espressif/esp-who.git
```

### 2.5 验证安装

重新打开 Arduino IDE，**文件** → **示例** 里应该能看到 `esp-who` 的示例。

**工具** → **开发板** → **ESP32 Arduino** → 选 **AI Thinker ESP32-CAM**。

---

## 3. 接线

只需要 3 根线，不用焊，母对母杜邦线直接插：

```
HC-SR501 (传感器)            ESP32-CAM 底座
      VCC  ────────────────→  5V
      GND  ────────────────→  GND
      OUT  ────────────────→  GPIO16
```

> **注意方向！** ESP32-CAM 底座上有引脚标注，对准插。

### 调整红外传感器

传感器背面有两个橙色旋钮，用小螺丝刀或指甲旋：

| 旋钮 | 标示 | 调到 | 说明 |
|------|------|------|------|
| 左边 | TIME / 延时 | **逆时针到底** | 检测后输出 ~2 秒 |
| 右边 | SENS / 灵敏度 | **顺时针到底** | 感应距离 ~7 米 |

---

## 4. 烧录 ESP32 固件

### 4.1 下载代码

从 GitHub 下载本项目：

```bash
git clone https://github.com/MisakiForacy/ZWUremotedoor.git
```

或者直接点 Code → Download ZIP。

### 4.2 修改配置

打开 `esp32_firmware/config.h`，**只需要改 WiFi 配置**：

```cpp
// 第 12 行左右
#define WIFI_SSID     "你的手机热点名"    // ← 改这里
#define WIFI_PASSWORD "你的手机热点密码"   // ← 改这里
```

> **JWT Token 不用管**——ESP32 只负责人脸识别，开门指令发给手机中继，手机中继才有 Token。

### 4.3 烧录

1. USB 线插 ESP32-CAM 底座，另一头插电脑
2. Arduino IDE → **工具** → **开发板** → **AI Thinker ESP32-CAM**
3. 其他设置保持默认：
   - Flash Size: `4MB (32Mb)`
   - Partition Scheme: `Huge APP (3MB No OTA/1MB SPIFFS)`
   - Upload Speed: `460800`

4. **按住 ESP32 上的 IO0 按钮**（旁边标着 IO0 的小黑钮）
5. 保持按住 IO0，**点一下 RST 按钮**（复位）
6. **松开 IO0**
7. Arduino IDE 点 **→ 上传**（右箭头）

> 烧录过程中 ESP32 底座上的 TX/RX 红灯会狂闪，等 Arduino IDE 显示 "Done uploading" 就成功了。

### 4.4 验证

烧录完成后，打开 **工具** → **串口监视器**，波特率选 **115200**。

会看到类似输出：

```
========================================
  DoorCam - ESP32 Face Entry System
========================================
[WiFi] Connecting to 你的热点名..
[WiFi] Connected! IP: 192.168.137.42
[CAM] Initialized (320x240 JPEG)
[FACE] Engine ready. 0 face(s) enrolled.
[MAIN] System ready! Waiting for IR trigger on GPIO13...
```

看到 "System ready" 说明固件烧录成功。

---

## 5. 手机端配置

ESP32 无法直连校园网（需要网页认证），所以用手机做中继。

### 5.1 手机开热点

- 安卓：设置 → 移动热点 → 开启
- 热点名和密码**必须和 config.h 里填的一样**
- 如果手机有「WiFi 共享」选项，打开（让手机同时连校园网和开热点）

### 5.2 安装 Termux

从 **F-Droid** 下载 Termux：[f-droid.org/packages/com.termux/](https://f-droid.org/packages/com.termux/)

> ⚠️ 不要用 Google Play 版本（太旧）。

### 5.3 安装依赖

打开 Termux，依次输入：

```bash
pkg update && pkg upgrade -y
pkg install python -y
pip install pyaes
```

### 5.4 创建中继服务器

在 Termux 中粘贴：

```bash
cat > ~/relay.py << 'EOF'
import json, base64, urllib.request, urllib.parse, pyaes
import http.server, socketserver, time

DOOR_API = "http://172.18.1.70:18080/api/mobile"
AES_KEY = b"abcdef0123456789"
AES_IV = b"abcdef0123456789"
JWT = "你的JWT_TOKEN放这里"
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
```

> **重要：** 把 `JWT = "你的JWT_TOKEN放这里"` 换成你的真实 Token（从门禁网页 URL 里取，见第 8 节）。

### 5.5 启动中继

```bash
python3 ~/relay.py
```

看到 `Relay on port 8766` 即启动成功。

### 5.6 测试中继

在 **PC 浏览器** 打开（手机 IP 从 Termux 运行 `ip addr` 查看）：

```
http://手机IP:8766/ping
```

返回 `{"status":"ok"}` 即正常。

---

## 6. 注册你的人脸

1. ESP32 上电后如果连不上 WiFi，会自动进入 **AP 配置模式**（蓝色 LED 快闪）
2. 手机 WiFi 连接 `DoorCam-Setup`（密码 `12345678`）
3. 手机浏览器打开 `http://192.168.4.1`
4. 点击「注册人脸」，输入你的名字
5. ESP32 自动拍 3 张——**正对摄像头，自然表情**
6. 提示注册成功后，**按一下 ESP32 上的 RST 按钮重启**

每次有人需要开门，也需按此方法注册。

### 人脸注册技巧

- 正面、微左侧、微右侧各拍一张
- 白天和晚上各注册一组
- 戴眼镜的话，摘眼镜和戴眼镜各拍几张
- 每多一组人脸数据，识别率就高很多

---

## 7. 安装到门口并测试

### 7.1 安装

- ESP32-CAM 用双面胶 / 3M 胶固定在**人脸高度（约 1.5 米）**
- HC-SR501 传感器朝向走廊方向
- MicroUSB 线接充电宝或插座
- 摄像头正面朝下微倾，拍人脸正面

### 7.2 自检测试

| 动作 | 预期结果 |
|------|---------|
| 上电 | LED 慢闪（待机中） |
| 手在红外前扫过 | LED 快闪，串口打印 "IR triggered" |
| 脸正对摄像头 | LED 双闪，串口打印 "MATCH" |
| 匹配成功 | LED 三闪 → **门开了！** |

### 7.3 LED 状态说明

| LED | 含义 |
|-----|------|
| 快闪 | AP 配置模式 |
| 慢闪（2 秒一次） | 待机中，等待红外触发 |
| 双闪 | 检测到人脸 |
| 三闪 | 识别成功，门已打开 |
| 长闪 | 人脸未识别 |

---

## 8. 获取你的 JWT Token

### 8.1 什么是 JWT Token

门禁网页 `http://172.18.1.70:9090/pages/index/index?token=xxxxx` 里的 `token=` 后面那一长串。

### 8.2 Token 过期了怎么办

重新登录门禁系统网页，从 URL 里复制新的 token，**更新 relay.py 第 7 行**：

```python
JWT = "你的新token"
```

然后重启中继：
```bash
pkill -f relay.py && python3 ~/relay.py
```

### 8.3 Token 多久过期

看 token 里的 `exp` 字段，通常是签发后 30 天。Termux 里可以查看：

```bash
python3 -c "
import base64, json, time
t = '你的token'
parts = t.split('.')
payload = parts[1] + '=' * (4 - len(parts[1]) % 4)
claims = json.loads(base64.urlsafe_b64decode(payload))
exp = claims['exp']
remaining = (exp - time.time()) / 86400
print(f'还有 {remaining:.0f} 天过期')
"
```

---

## 9. 故障排除

### ESP32 相关

| 现象 | 原因 | 解决 |
|------|------|------|
| 烧录失败 "Connecting..." | 没进烧录模式 | 按住 IO0 → 点 RST → 松 IO0 → 再点上传 |
| 反复重启 | 供电不足 | 换个 5V 2A 充电器，不要用电脑 USB 口 |
| 拍照花屏或绿屏 | 摄像头排线松了 | 按压排线卡扣使其卡紧 |
| 连不上手机热点 | 热点名或密码错了 | 检查 config.h 拼写 |
| LED 不亮 | ESP32-CAM 的 LED 是 GPIO33 | 代码已配置正确，不亮可能烧了 |

### 人脸识别相关

| 现象 | 原因 | 解决 |
|------|------|------|
| 检测不到人脸 | 光线太暗 | 加 LED 补光灯 |
| 识别率低 | 注册时和识别时光线不同 | 不同光线各注册一组 |
| 识别率低 | 注册角度单一 | 正面+微侧+微侧共 3 组 |
| 红外一直触发 | 对着窗户或空调 | 调低灵敏度，避开热源 |

### 手机中继相关

| 现象 | 原因 | 解决 |
|------|------|------|
| 开不了门 | 手机中继没运行 | Termux 中 `python3 ~/relay.py` |
| 开不了门 | Token 过期 | 更新 `relay.py` 中的 JWT |
| 端口被占 | 之前没关 | `pkill -f relay.py` 再启动 |
| 手机热点断 | 手机息屏断热点 | 设置→热点→允许后台运行 |

### 网络相关

| 现象 | 原因 | 解决 |
|------|------|------|
| ESP32 连不上手机热点 | 距离太远 | ESP32 和手机距离 < 5 米 |
| 手机中继调不了 API | 校园网断了 | 校园网恢复后自动通 |
| 有人经过总开门 | 灵敏度太高 | 调 HC-SR501 逆时针降低 |

---

## 完整架构图

```
┌──────────────────────────────────────────────────────────────────┐
│                                                                    │
│  寝室门口                                                          │
│  ┌──────────┐  杜邦线3根   ┌──────────┐                           │
│  │HC-SR501  ├─────────────→│ESP32-CAM │   WiFi                   │
│  │红外传感器│  VCC/GND/OUT │          │   连热点                  │
│  └──────────┘              │摄像头拍照├──────────────┐            │
│                            │本地人脸识别│              │            │
│                            │ESP-WHO运行│              │            │
│                            └──────────┘              │            │
│  ▲ 充电宝/电源供电                                    │            │
│                                                       ▼            │
│                                               ┌──────────────┐   │
│  寝室里                                         │  手机 (安卓) │   │
│                                               │              │   │
│                                               │ Termux运行    │   │
│                                               │ relay.py     │   │
│  ┌──────────┐  AES加密API                     │ :8766/open   │   │
│  │校园网路由器├───172.18.1.70:18080─────────────│ 中继开门请求  │   │
│  │          │                                  │              │   │
│  └──────────┘                                  │ 连校园WiFi    │   │
│      ▲                                         │ 开热点给ESP32 │   │
│      │                                         └──────────────┘   │
│      │                                                             │
│  ┌───┴────────┐                                                    │
│  │ 门禁控制器  │                                                    │
│  │ 开门指令    │                                                    │
│  └────────────┘                                                    │
│                                                                    │
└──────────────────────────────────────────────────────────────────┘
```

## 给室友加人脸

室友也想用？连上 `DoorCam-Setup` WiFi → `192.168.4.1` → 注册人脸就行。ESP32 最多存 20 个人。

## 安全提醒

- 手机热点设复杂密码
- Token 用 GitHub 发隐私 Issues，别发微信/QQ
- 用 Tailscale 设固定 IP，避免用公网暴露 SSH
- 定期更新 Token

## 致谢

基于 [ESP-WHO](https://github.com/espressif/esp-who) 人脸识别框架，门禁 API 来自 ZWU 智慧门禁系统。

## License

MIT - 随便用，随便改，欢迎 PR。
