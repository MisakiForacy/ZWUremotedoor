/**
 * config.h - ESP32-CAM (AI-Thinker) 门禁摄像头配置文件
 *
 * 硬件: ESP32-CAM-MB + OV2640/OV3660 + HC-SR501
 * 改 WiFi 名/密码即可使用
 */
#ifndef CONFIG_H
#define CONFIG_H

// ============================================================
// 开门模式
// ============================================================
// RELAY_MODE=1: ESP32 → 手机中继 → 门禁API (推荐!)
// RELAY_MODE=0: ESP32 → WiFi直连API (需无认证网络)
#define RELAY_MODE  1
#define RELAY_HOST  "192.168.137.1"          // 手机热点网关 (通常为此IP)
#define RELAY_PORT  8766

// WiFi 配置 (连手机热点)
#define WIFI_SSID     "你的手机热点名"
#define WIFI_PASSWORD "热点密码"

// ============================================================
// 门禁 API 配置 (RELAY_MODE=0 时使用)
// ============================================================
#define DOOR_API_HOST "172.18.1.70"
#define DOOR_API_PORT 18080
#define JWT_TOKEN "YOUR_JWT_TOKEN_HERE"

// AES-128-CBC 密钥 (和 "掌门灵通" App 一致)
#define AES_KEY  "abcdef0123456789"
#define AES_IV   "abcdef0123456789"

// ============================================================
// 摄像头引脚 (ESP32-CAM AI-Thinker 标准定义)
// 来源: Arduino ESP32 开发板包 camera_pins.h
// ============================================================
#define CAM_PIN_PWDN    32
#define CAM_PIN_RESET   -1
#define CAM_PIN_XCLK     0
#define CAM_PIN_SIOD    26
#define CAM_PIN_SIOC    27
#define CAM_PIN_Y9      35   // D7
#define CAM_PIN_Y8      34   // D6
#define CAM_PIN_Y7      39   // D5
#define CAM_PIN_Y6      36   // D4
#define CAM_PIN_Y5      21   // D3
#define CAM_PIN_Y4      19   // D2
#define CAM_PIN_Y3      18   // D1
#define CAM_PIN_Y2       5   // D0
#define CAM_PIN_VSYNC   25
#define CAM_PIN_HREF    23
#define CAM_PIN_PCLK    22

// 兼容 camera.h 的宏
#define CAM_PIN_D0  CAM_PIN_Y2
#define CAM_PIN_D1  CAM_PIN_Y3
#define CAM_PIN_D2  CAM_PIN_Y4
#define CAM_PIN_D3  CAM_PIN_Y5
#define CAM_PIN_D4  CAM_PIN_Y6
#define CAM_PIN_D5  CAM_PIN_Y7
#define CAM_PIN_D6  CAM_PIN_Y8
#define CAM_PIN_D7  CAM_PIN_Y9

// ============================================================
// 红外传感器 & LED 引脚
// ============================================================
// ESP32-CAM 可用引脚:
//   GPIO16 - 完全空闲，接 HC-SR501 OUT ✅
//   GPIO4  - 板载闪光灯 (写 HIGH 点亮)
//   GPIO33 - 板载红色LED (写 LOW 点亮)
//   GPIO1/3 - UART串口，不要占用！
//   GPIO12/13/14/15 - SD卡，不用SD卡时可占用
#define IR_SENSOR_PIN   16   // HC-SR501 OUT 接这里
#define FLASH_LED_PIN    4   // 板载白色补光LED (HIGH=亮)
#define STATUS_LED_PIN  33   // 板载红色状态LED (LOW=亮)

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
