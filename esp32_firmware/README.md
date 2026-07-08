# DoorCam - ESP32 门禁固件

## 一、烧录准备

### 方式 A: Arduino IDE（推荐新手）

1. 安装 ESP32 开发板：
   - 文件 → 首选项 → 附加开发板管理器网址
   - 填入 `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
   - 工具 → 开发板管理器 → 搜索 `esp32` → 安装

2. 安装 ESP-WHO 库：
   - 下载 https://github.com/espressif/esp-who/archive/refs/heads/master.zip
   - 解压到 `Documents/Arduino/libraries/esp-who/`

3. 安装 ArduinoJson 库：
   - 工具 → 管理库 → 搜索 `ArduinoJson` → 安装 v7.x

4. 配置开发板：
   - 工具 → 开发板 → `AI Thinker ESP32-CAM`
   - Flash Size: `4MB`
   - Partition Scheme: `Huge APP`

5. 打开 `esp32_doorcam.ino` → 点击上传

### 方式 B: PlatformIO（推荐进阶）

```bash
pip install platformio
cd esp32_firmware
pio run -t upload
```

## 二、修改配置

编辑 `config.h`：

```cpp
#define WIFI_SSID     "你的校园WiFi名"
#define WIFI_PASSWORD "你的校园WiFi密码"
```

JWT token 如果过期，更新 `DOOR_API_HOST`、`JWT_TOKEN` 等。

## 三、首次使用

1. **上电**：给 ESP32-CAM 插 5V
2. **配网**：
   - 如果 WiFi 连不上，自动进入 AP 模式
   - 手机连 `DoorCam-Setup`（密码 12345678）
   - 浏览器打开 `192.168.4.1`
3. **注册人脸**：
   - 在 Web 页面点「注册人脸」
   - ESP32 会用自带摄像头连拍 3 张
4. **测试**：
   - 站在摄像头前
   - HC-SR501 感应到人 → 摄像头启动
   - 识别成功 → 自动开门

## 四、接线

```
HC-SR501          ESP32-CAM
  VCC   ───→   VCC (5V)
  GND   ───→   GND
  OUT   ───→   GPIO16
```

## 五、LED 状态

| LED 闪烁 | 含义 |
|----------|------|
| 快闪 (200ms) | AP 配置模式 |
| 慢闪 (2s) | 待机中 |
| 常亮 | WiFi 已连接 |
| 双闪 | 检测到人脸 |
| 三闪 | 开门成功 |
| 长闪 | 未识别 |

## 六、故障排除

| 问题 | 解决 |
|------|------|
| 摄像头不工作 | 检查供电（5V 至少 1A） |
| 人脸检测不到 | 加补光 LED，距离 0.5-1m |
| 识别率低 | 重新注册 3 张不同角度 |
| 开门 API 失败 | 确认 ESP32 能 ping 通 `172.18.1.70` |
| JWT 过期 | 更新 config.h 中的 `JWT_TOKEN` |
| 红外不触发 | 调 HC-SR501 上电位器（逆时针增加灵敏度）|
