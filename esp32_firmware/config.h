/**
 * config.h - ESP32-S3 门禁摄像头配置文件
 * 修改 WiFi 信息为你宿舍的即可使用
 */
#ifndef CONFIG_H
#define CONFIG_H

// ============================================================
// 开门模式
// ============================================================
// RELAY_MODE=1: ESP32 → PC中继 → 门禁API (ESP32连PC热点)
// RELAY_MODE=0: ESP32 直接WiFi调 API (需无认证WiFi)
#define RELAY_MODE  1
#define RELAY_HOST  "192.168.137.1"
#define RELAY_PORT  8766

// WiFi 配置
#define WIFI_SSID     "你的PC热点名"
#define WIFI_PASSWORD "热点密码"

// ============================================================
// 门禁 API 配置
// ============================================================
#define DOOR_API_HOST "172.18.1.70"
#define DOOR_API_PORT 18080
#define DOOR_API_PATH "/api/mobile/remote-door-open"
#define JWT_TOKEN "eyJhbGciOiJIUzI1NiJ9.eyJqdGkiOiJ3eDM0ZDg1ZDJkMGFhNTdmOGUiLCJpYXQiOjE3ODI3MjU2MDksInN1YiI6IjIwMjMwMTM5OTAiLCJleHAiOjE3ODUzMTc2MDl9.hdFHslyb32MB_jyweXq7h9FlablM3AuSFzTWTRzuSQ8"

// AES-128-CBC 密钥（和手机 App 一致）
#define AES_KEY  "abcdef0123456789"
#define AES_IV   "abcdef0123456789"

// ============================================================
// 摄像头引脚 (ESP32-S3-EYE 默认)
// ============================================================
#define CAM_PIN_PWDN  -1
#define CAM_PIN_RESET -1
#define CAM_PIN_XCLK  15
#define CAM_PIN_SIOD   4
#define CAM_PIN_SIOC   5
#define CAM_PIN_D7    16
#define CAM_PIN_D6    17
#define CAM_PIN_D5    18
#define CAM_PIN_D4    12
#define CAM_PIN_D3    10
#define CAM_PIN_D2     8
#define CAM_PIN_D1     9
#define CAM_PIN_D0    11
#define CAM_PIN_VSYNC  6
#define CAM_PIN_HREF   7
#define CAM_PIN_PCLK  13

// ============================================================
// 红外传感器 & LED 引脚
// ============================================================
#define IR_SENSOR_PIN   1    // HC-SR501 数字输出
#define LED_STATUS_PIN  48   // 状态指示灯 (ESP32-S3 内置LED)
#define FLASH_LED_PIN    2   // 补光 LED

// ============================================================
// 人脸识别参数
// ============================================================
#define IR_TRIGGER_MS      1000   // 红外持续触发时间 (ms)
#define CAMERA_TIMEOUT_MS  10000  // 摄像头工作超时 (ms)
#define CAPTURE_INTERVAL   300    // 两次检测间隔 (ms)
#define MATCH_THRESHOLD    0.6f   // 匹配阈值 (越低越严格)
#define MAX_ENROLLED_FACES 20     // 最多存储多少人脸

// ============================================================
// Web 管理界面 (AP 模式)
// ============================================================
#define AP_SSID     "DoorCam-Setup"
#define AP_PASSWORD "12345678"
#define WEB_PORT    80

#if __has_include("config_secret.h")
  #include "config_secret.h"  // 覆盖上面的配置（不提交到 git）
#endif

#endif
