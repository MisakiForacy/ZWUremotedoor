/**
 * esp32_doorcam.ino - ESP32-CAM 门禁摄像头主程序
 *
 * 功能:
 *   1. 红外传感器检测到人 → 唤醒
 *   2. 摄像头拍照 → 人脸检测 + 识别
 *   3. 识别通过 → WiFi 调门禁 API 开门
 *   4. LED 指示灯显示状态
 *
 * 硬件: ESP32-CAM (OV2640/OV3660) + HC-SR501 红外传感器
 *
 * 编译环境: Arduino IDE (ESP32 开发板包)
 * 依赖库: ESP-WHO (https://github.com/espressif/esp-who)
 *
 * 接线:
 *   HC-SR501 VCC → ESP32 5V (或 3.3V)
 *   HC-SR501 GND → ESP32 GND
 *   HC-SR501 OUT → GPIO13 (可改 config.h 中 IR_SENSOR_PIN)
 *
 * 首次使用:
 *   1. 上电后等待蓝色 LED 快闪 (AP 模式)
 *   2. 手机连接 WiFi "DoorCam-Setup" (密码 12345678)
 *   3. 浏览器打开 192.168.4.1
 *   4. 先配置 WiFi → 再注册人脸
 */

#include <Arduino.h>
#include <WiFi.h>
#include "soc/soc.h"
#include "soc/rtc_cntl_reg.h"
#include "config.h"
#include "camera.h"
#include "crypto.h"
#include "door_api.h"
#include "face_engine.h"
#include "web_interface.h"

// ============================================================
// 系统状态
// ============================================================
enum SystemMode {
    MODE_SETUP,      // AP 模式：WiFi 配置 + 人脸注册
    MODE_NORMAL,     // 正常工作模式
};

static SystemMode mode = MODE_NORMAL;
static unsigned long ir_trigger_start = 0;
static bool camera_active = false;
static unsigned long camera_start_time = 0;
static int door_open_count = 0;

// ============================================================
// WiFi 连接
// ============================================================
static bool wifi_connect() {
    Serial.printf("[WiFi] Connecting to %s", WIFI_SSID);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

    int attempts = 0;
    while (WiFi.status() != WL_CONNECTED && attempts < 30) {
        delay(500);
        Serial.print(".");
        attempts++;
    }

    if (WiFi.status() == WL_CONNECTED) {
        Serial.printf("\n[WiFi] Connected! IP: %s\n", WiFi.localIP().toString().c_str());
        digitalWrite(STATUS_LED_PIN, LED_ON);  // 红灯常亮 = 已连接
        return true;
    } else {
        Serial.println("\n[WiFi] Failed! Entering setup mode...");
        return false;
    }
}

// ============================================================
// 红外传感器
// ============================================================
static void ir_init() {
    pinMode(IR_SENSOR_PIN, INPUT);
    Serial.println("[IR] Sensor initialized");
}

/**
 * 检测红外传感器是否被持续触发
 * @return true = 有人停留超过阈值
 */
static bool ir_detected() {
    if (digitalRead(IR_SENSOR_PIN) == HIGH) {
        if (ir_trigger_start == 0) {
            ir_trigger_start = millis();  // 开始计时
        }
        unsigned long elapsed = millis() - ir_trigger_start;
        return elapsed >= IR_TRIGGER_MS;  // 持续 1 秒
    } else {
        ir_trigger_start = 0;
        return false;
    }
}

// ============================================================
// LED 指示灯
// ============================================================
/*
 * 状态指示灯 (GPIO48, ESP32-S3 内置LED; ESP32-CAM 闪烁闪光灯)
 *   快闪 (200ms) - WiFi 断开 / AP 模式
 *   慢闪 (1s)   - 待机中
 *   常亮        - WiFi 已连接
 *   双闪        - 人脸检测中
 *   三闪        - 开门成功
 *   长闪        - 识别失败
 */

// GPIO33 低电平有效: LOW=亮, HIGH=灭
#define LED_ON   LOW
#define LED_OFF  HIGH

static void led_blink(int times, int delay_ms) {
    for (int i = 0; i < times; i++) {
        digitalWrite(STATUS_LED_PIN, LED_ON);
        delay(delay_ms / 2);
        digitalWrite(STATUS_LED_PIN, LED_OFF);
        if (i < times - 1) delay(delay_ms / 2);
    }
}

static void led_indicate_waiting() {
    static unsigned long last = 0;
    if (millis() - last > 2000) {
        last = millis();
        digitalWrite(STATUS_LED_PIN, !digitalRead(STATUS_LED_PIN));
    }
}

// ============================================================
// 人脸识别 + 开门
// ============================================================
#define MAX_FACE_BOXES 5
static dl_detect_result_t face_boxes[MAX_FACE_BOXES];

static float face_features[512];  // 存放提取的人脸特征

/**
 * 一次完整的 "拍照 → 检测 → 识别 → 开门" 流程
 * @return      true = 识别成功并开了门
 */
static bool do_face_recognition_and_open() {
    // 1. 拍照 (JPEG 转 RGB 用于人脸检测)
    size_t jpeg_size;
    if (!camera_capture_jpeg(jpeg_buf, &jpeg_size, JPEG_BUF_SIZE)) {
        Serial.println("[MAIN] Capture failed");
        return false;
    }

    // JPEG → RGB888 (简易转换)
    // ESP32-CAM 可以直接取 RGB565 → 转换
    camera_fb_t *fb = esp_camera_fb_get();
    if (!fb) return false;

    bool fmt_is_jpeg = (fb->format == PIXFORMAT_JPEG);
    esp_camera_fb_return(fb);

    // 用 RGB 帧做人脸检测
    sensor_t *s = esp_camera_sensor_get();
    s->set_pixformat(s, PIXFORMAT_RGB565);
    delay(50);

    camera_fb_t *rgb_fb = esp_camera_fb_get();
    if (!rgb_fb) {
        s->set_pixformat(s, PIXFORMAT_JPEG);
        return false;
    }

    // RGB565 → RGB888
    uint16_t *pixels = (uint16_t*)rgb_fb->buf;
    int width = rgb_fb->width;
    int height = rgb_fb->height;
    uint8_t *rgb888 = (uint8_t*)malloc(width * height * 3);
    if (!rgb888) {
        esp_camera_fb_return(rgb_fb);
        s->set_pixformat(s, PIXFORMAT_JPEG);
        return false;
    }

    for (int i = 0; i < width * height; i++) {
        uint16_t px = pixels[i];
        rgb888[i*3 + 0] = ((px >> 11) & 0x1F) << 3;  // R
        rgb888[i*3 + 1] = ((px >> 5)  & 0x3F) << 2;  // G
        rgb888[i*3 + 2] = (px & 0x1F) << 3;           // B
    }
    esp_camera_fb_return(rgb_fb);
    s->set_pixformat(s, PIXFORMAT_JPEG);

    // 2. 人脸检测
    int face_count = face_detect(rgb888, width, height, face_boxes, MAX_FACE_BOXES);
    Serial.printf("[MAIN] Detected %d face(s)\n", face_count);

    if (face_count == 0) {
        free(rgb888);
        return false;
    }

    // LED 双闪 = 检测到人脸
    led_blink(2, 200);

    // 3. 对每张脸做识别
    bool opened = false;
    for (int i = 0; i < face_count; i++) {
        if (face_boxes[i].score < 0.5f) continue;  // 低置信度跳过

        int feat_dim = face_extract_features(rgb888, width, height,
                                              &face_boxes[i],
                                              face_features, 512);
        if (feat_dim == 0) continue;

        int matched_id = face_find_match(face_features, feat_dim);
        if (matched_id > 0) {
            Serial.printf("[MAIN] MATCHED: ID %d! Opening door...\n", matched_id);
            led_blink(3, 150);  // 三闪 = 识别成功

            // 4. 开门
            if (open_first_door()) {
                opened = true;
                door_open_count++;
                Serial.printf("[MAIN] Total opens: %d\n", door_open_count);
            }
            break;
        }
    }

    free(rgb888);

    if (!opened) {
        Serial.println("[MAIN] No match found");
        led_blink(1, 800);  // 长闪 = 未识别
    }

    return opened;
}

// ============================================================
// 初始化
// ============================================================
void setup() {
    Serial.begin(115200);
    delay(1000);
    Serial.println("\n\n========================================");
    Serial.println("  DoorCam - ESP32 Face Entry System");
    Serial.println("========================================");

    // I/O
    pinMode(IR_SENSOR_PIN, INPUT);
    pinMode(STATUS_LED_PIN, OUTPUT);
    pinMode(FLASH_LED_PIN, OUTPUT);
    digitalWrite(FLASH_LED_PIN, LOW);
    digitalWrite(STATUS_LED_PIN, LED_OFF);  // 初始灭灯

    // 禁用 brownout detector (防供电不足重启)
    WRITE_PERI_REG(RTC_CNTL_BROWN_OUT_REG, 0);

    ir_init();

    // WiFi: 尝试连接，失败进入 AP 模式
    if (wifi_connect()) {
        mode = MODE_NORMAL;

        // 初始化摄像头
        if (!camera_init()) {
            Serial.println("[MAIN] Camera init FAILED! Check wiring.");
            mode = MODE_SETUP;
        }

        // 初始化人脸引擎
        if (mode == MODE_NORMAL && !face_engine_init()) {
            Serial.println("[MAIN] Face engine init FAILED!");
            mode = MODE_SETUP;
        }

        // 启动 Web 管理
        web_start_sta();

    } else {
        mode = MODE_SETUP;
        // 启动 AP 模式
        web_start_ap();
    }

    if (mode == MODE_NORMAL) {
        Serial.printf("[MAIN] System ready! Waiting for IR trigger on GPIO%d...\n",
                      IR_SENSOR_PIN);
    } else {
        Serial.println("[MAIN] Setup mode - connect to DoorCam-Setup WiFi");
    }
}

// ============================================================
// 主循环
// ============================================================
void loop() {
    web_loop();  // 处理 Web 请求

    if (mode == MODE_SETUP) {
        led_blink(1, 200);  // 快闪 = AP 模式
        delay(800);
        return;
    }

    // ====== 正常工作模式 ======
    if (!camera_active) {
        // 待机：监控红外
        if (ir_detected()) {
            Serial.println("[MAIN] IR triggered! Activating camera...");
            camera_active = true;
            camera_start_time = millis();

            // 重新初始化摄像头 (如果之前关了)
            if (!camera_init()) {
                Serial.println("[MAIN] Camera re-init failed!");
                camera_active = false;
                return;
            }
        } else {
            led_indicate_waiting();
            delay(100);
        }
    } else {
        // 摄像头工作中：循环检测人脸
        unsigned long elapsed = millis() - camera_start_time;

        if (elapsed > CAMERA_TIMEOUT_MS) {
            // 超时：关闭摄像头
            Serial.println("[MAIN] Timeout. Deactivating camera.");
            camera_active = false;
            camera_deinit();
            delay(500);
            return;
        }

        // 尝试识别
        if (do_face_recognition_and_open()) {
            // 识别成功 → 关门摄像头 (省电)
            camera_active = false;
            camera_deinit();
            delay(3000);  // 冷却 3 秒，防重复开门
            ir_trigger_start = 0;
        } else {
            // 未识别 → 等一会再试
            delay(CAPTURE_INTERVAL);
        }
    }
}
