/**
 * camera.h - OV2640/OV5640 摄像头初始化与拍照
 * 支持 JPEG 和 RGB565 两种输出
 */
#ifndef CAMERA_H
#define CAMERA_H

#include <Arduino.h>
#include "esp_camera.h"

// 摄像头配置
static camera_config_t camera_config = {
    .pin_pwdn       = CAM_PIN_PWDN,
    .pin_reset      = CAM_PIN_RESET,
    .pin_xclk       = CAM_PIN_XCLK,
    .pin_sccb_sda   = CAM_PIN_SIOD,
    .pin_sccb_scl   = CAM_PIN_SIOC,
    .pin_d7         = CAM_PIN_D7,
    .pin_d6         = CAM_PIN_D6,
    .pin_d5         = CAM_PIN_D5,
    .pin_d4         = CAM_PIN_D4,
    .pin_d3         = CAM_PIN_D3,
    .pin_d2         = CAM_PIN_D2,
    .pin_d1         = CAM_PIN_D1,
    .pin_d0         = CAM_PIN_D0,
    .pin_vsync      = CAM_PIN_VSYNC,
    .pin_href       = CAM_PIN_HREF,
    .pin_pclk       = CAM_PIN_PCLK,
    .xclk_freq_hz   = 20000000,       // 20MHz XCLK
    .ledc_timer     = LEDC_TIMER_0,
    .ledc_channel   = LEDC_CHANNEL_0,
    .pixel_format   = PIXFORMAT_JPEG, // JPEG 输出（用于 HTTP）
    .frame_size     = FRAMESIZE_QVGA, // 320x240
    .jpeg_quality   = 12,             // 0-63, 越低质量越好
    .fb_count       = 2,              // 双缓冲
    .grab_mode      = CAMERA_GRAB_WHEN_EMPTY,
};

/**
 * 初始化摄像头
 */
static bool camera_init() {
    esp_err_t err = esp_camera_init(&camera_config);
    if (err != ESP_OK) {
        Serial.printf("[CAM] Init failed: 0x%x\n", err);
        return false;
    }

    // 配置传感器
    sensor_t *s = esp_camera_sensor_get();
    if (s) {
        s->set_brightness(s, 0);      // -2 to 2
        s->set_contrast(s, 0);        // -2 to 2
        s->set_saturation(s, 0);      // -2 to 2
        s->set_special_effect(s, 0);  // 0=none
        s->set_whitebal(s, 1);        // auto white balance
        s->set_awb_gain(s, 1);        // auto gain
        s->set_wb_mode(s, 0);         // auto
        s->set_exposure_ctrl(s, 1);   // auto exposure
        s->set_aec2(s, 1);            // auto exposure DSP
        s->set_ae_level(s, 0);
        s->set_aec_value(s, 300);
        s->set_gain_ctrl(s, 1);       // auto gain
        s->set_agc_gain(s, 0);
        s->set_gainceiling(s, (gainceiling_t)0);
        s->set_bpc(s, 0);
        s->set_wpc(s, 1);
        s->set_raw_gma(s, 1);
        s->set_lenc(s, 1);
        s->set_hmirror(s, 0);
        s->set_vflip(s, 0);
        s->set_dcw(s, 1);
        s->set_colorbar(s, 0);
        s->set_framesize(s, FRAMESIZE_QVGA);
    }

    // 传感器沉降
    delay(100);
    // 丢弃前几帧
    for (int i = 0; i < 5; i++) {
        camera_fb_t *fb = esp_camera_fb_get();
        if (fb) esp_camera_fb_return(fb);
        delay(50);
    }

    Serial.println("[CAM] Initialized (320x240 JPEG)");
    return true;
}

/**
 * 拍照，返回 JPEG 数据
 * @param[out] buf  输出 buffer (需调用者分配足够空间)
 * @param[out] len  实际数据长度
 * @return          是否成功
 */
static bool camera_capture_jpeg(uint8_t* buf, size_t* len, size_t max_len) {
    camera_fb_t *fb = esp_camera_fb_get();
    if (!fb) {
        Serial.println("[CAM] Capture failed!");
        return false;
    }

    if (fb->len <= max_len) {
        memcpy(buf, fb->buf, fb->len);
        *len = fb->len;
    } else {
        Serial.printf("[CAM] Image too large: %zu > %zu\n", fb->len, max_len);
        esp_camera_fb_return(fb);
        return false;
    }

    esp_camera_fb_return(fb);
    return true;
}

/**
 * 拍照并转为 RGB888 (用于人脸检测)
 */
static camera_fb_t* camera_capture_rgb() {
    // 切换到 RGB565 模式
    sensor_t *s = esp_camera_sensor_get();
    s->set_pixformat(s, PIXFORMAT_RGB565);

    delay(100);
    camera_fb_t *fb = esp_camera_fb_get();

    // 切回 JPEG
    s->set_pixformat(s, PIXFORMAT_JPEG);
    delay(100);

    return fb;
}

/**
 * 关闭摄像头（进入低功耗）
 */
static void camera_deinit() {
    esp_camera_deinit();
    Serial.println("[CAM] Deinitialized");
}

#endif
