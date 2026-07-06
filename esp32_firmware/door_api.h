/**
 * door_api.h - 调用门禁 API 开门
 * 加密请求 → HTTP POST → 解密响应
 */
#ifndef DOOR_API_H
#define DOOR_API_H

#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include "crypto.h"

/**
 * 调用加密门禁 API
 * @param endpoint   API 路径 (如 "doors", "remote-door-open")
 * @param params     JSON 参数字符串
 * @param method     "GET" 或 "POST"
 * @return           JSON 响应字符串 (已解密)
 */
static String door_api_call(const String& endpoint, const String& params_json,
                            const String& method = "POST") {
    // 1. AES 加密参数
    String encrypted = aes_encrypt(params_json, AES_KEY, AES_IV);
    encrypted.trim();
    encrypted.replace("\n", "");

    // 2. 构造请求
    String url = String("http://") + DOOR_API_HOST + ":" + DOOR_API_PORT;
    if (method == "GET") {
        url += DOOR_API_PATH + endpoint + "?str=" + urlEncode(encrypted);
    } else {
        url += "/api/mobile/" + endpoint;
    }

    HTTPClient http;
    http.begin(url);
    http.addHeader("zhangmenWebappToken", JWT_TOKEN);
    http.addHeader("Content-Type", "application/x-www-form-urlencoded");

    int code;
    String response;

    if (method == "GET") {
        code = http.GET();
    } else {
        code = http.POST(encrypted);
    }

    if (code == HTTP_CODE_OK) {
        String resp_body = http.getString();
        // 解密响应
        response = aes_decrypt(resp_body, AES_KEY, AES_IV);
    } else {
        response = "{\"result\":-1,\"message\":\"HTTP " + String(code) + "\"}";
    }

    http.end();
    return response;
}

/**
 * URL 编码
 */
static String urlEncode(const String& str) {
    String encoded = "";
    for (size_t i = 0; i < str.length(); i++) {
        char c = str[i];
        if (isAlphaNumeric(c) || c == '-' || c == '_' || c == '.' || c == '~') {
            encoded += c;
        } else {
            char buf[4];
            snprintf(buf, sizeof(buf), "%%%02X", (unsigned char)c);
            encoded += buf;
        }
    }
    return encoded;
}

/**
 * 获取门锁列表
 */
static String get_doors() {
    return door_api_call("doors", "{}", "GET");
}

/**
 * 远程开门！
 * @param door_code 门锁 ID (如 "01000002000500000077")
 * @return JSON 字符串，result==0 表示成功
 */
static String open_door(const String& door_code) {
    String params = "{\"doorCode\":\"" + door_code + "\"}";
    return door_api_call("remote-door-open", params, "POST");
}

/**
 * 获取门锁列表并打开第一扇门
 * @return 开门是否成功
 */
#if RELAY_MODE
/**
 * 中继模式: ESP32 → PC → 门禁 API
 * 只发一个 GET /open 给 PC，PC 负责加密和 API 调用
 */
static bool open_first_door() {
    String url = String("http://") + RELAY_HOST + ":" + RELAY_PORT + "/open";
    HTTPClient http;
    http.begin(url);
    int code = http.GET();

    if (code == HTTP_CODE_OK) {
        String resp = http.getString();
        JsonDocument doc;
        deserializeJson(doc, resp);
        bool ok = doc["success"].as<bool>();
        Serial.printf("[API] Relay: %s\n", ok ? "SUCCESS" : "FAILED");
        http.end();
        return ok;
    } else {
        Serial.printf("[API] Relay HTTP error: %d\n", code);
        http.end();
        return false;
    }
}
#else
static bool open_first_door() {
    Serial.println("[API] Getting door list...");
    String resp = get_doors();

    // 解析 JSON
    JsonDocument doc;
    DeserializationError err = deserializeJson(doc, resp);
    if (err) {
        Serial.printf("[API] JSON parse error: %s\n", err.c_str());
        return false;
    }

    if (doc["result"].as<int>() != 0) {
        Serial.printf("[API] Doors API error: %s\n", doc["message"].as<const char*>());
        return false;
    }

    JsonArray doors = doc["data"].as<JsonArray>();
    if (doors.size() == 0) {
        Serial.println("[API] No doors found!");
        return false;
    }

    const char* code = doors[0]["code"].as<const char*>();
    const char* name = doors[0]["doorInfo"].as<const char*>();
    Serial.printf("[API] Opening: %s (%s)\n", name, code);

    String result = open_door(String(code));
    JsonDocument doc2;
    deserializeJson(doc2, result);

    if (doc2["result"].as<int>() == 0) {
        Serial.printf("[API] SUCCESS: %s\n", doc2["message"].as<const char*>());
        return true;
    } else {
        Serial.printf("[API] FAILED: %s\n", doc2["message"].as<const char*>());
        return false;
    }
}
#endif  // RELAY_MODE

#endif  // DOOR_API_H
