/**
 * web_interface.h - ESP32 Web 管理界面
 * 用于: WiFi 配置 / 人脸注册 / 人脸删除 / 实时预览
 *
 * 长按 GPIO0 3秒 → 进入 AP 模式 → 连接 WiFi "DoorCam-Setup"
 * → 浏览器打开 192.168.4.1 → 管理界面
 */
#ifndef WEB_INTERFACE_H
#define WEB_INTERFACE_H

#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include "camera.h"
#include "face_engine.h"

static WebServer server(WEB_PORT);

// JPEG 缓冲区
#define JPEG_BUF_SIZE (64 * 1024)  // 64KB
static uint8_t jpeg_buf[JPEG_BUF_SIZE];
static size_t jpeg_len = 0;

// 注册状态
static bool enroll_mode = false;
static String enroll_name = "";
static int enroll_count = 0;
static float enroll_features[3][512];  // 拍 3 张取平均
static int enroll_feat_dim = 0;

// ============================================================
// HTML 页面
// ============================================================
static const char INDEX_HTML[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>DoorCam 管理</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,sans-serif;background:#0f172a;color:#e2e8f0;padding:15px;max-width:400px;margin:auto}
h1{font-size:1.3rem;text-align:center;margin:10px 0}
.card{background:#1e293b;border-radius:10px;padding:15px;margin:10px 0}
.card h2{font-size:.95rem;margin-bottom:10px;color:#38bdf8}
.btn{display:block;width:100%;padding:12px;margin:8px 0;border:none;border-radius:8px;font-size:1rem;font-weight:600;cursor:pointer}
.btn-blue{background:#38bdf8;color:#0f172a}
.btn-green{background:#4ade80;color:#0f172a}
.btn-red{background:#f87171;color:#0f172a}
.btn-gray{background:#475569;color:#e2e8f0}
input[type=text]{width:100%;padding:10px;border-radius:6px;border:1px solid #334155;background:#0f172a;color:#e2e8f0;font-size:1rem;margin:5px 0}
.preview{width:100%;border-radius:8px;margin:10px 0;background:#000}
.face-item{display:flex;justify-content:space-between;align-items:center;padding:8px 12px;background:#0f172a;border-radius:6px;margin:5px 0;font-size:.9rem}
.face-item .del{color:#f87171;font-weight:700;padding:4px 8px;cursor:pointer}
.log{font-size:.75rem;color:#64748b;margin-top:10px;max-height:80px;overflow-y:auto}
</style>
</head>
<body>
<h1>DoorCam</h1>

<div class="card">
  <h2>实时预览</h2>
  <img class="preview" src="/capture" id="preview" onload="this.style.display='block'">
  <button class="btn btn-gray" onclick="document.getElementById('preview').src='/capture?'+Date.now()">刷新画面</button>
</div>

<div class="card">
  <h2>注册人脸</h2>
  <input type="text" id="enrollName" placeholder="输入姓名...">
  <button class="btn btn-green" onclick="startEnroll()">开始注册</button>
  <p id="enrollStatus" style="font-size:.8rem;color:#94a3b8;margin-top:5px"></p>
</div>

<div class="card">
  <h2>已注册人脸</h2>
  <div id="faceList">加载中...</div>
</div>

<div class="log" id="logBox"></div>

<script>
function log(m){var d=document.getElementById('logBox');d.innerHTML+='<div>'+m+'</div>';d.scrollTop=d.scrollHeight}

function startEnroll(){
    var name=document.getElementById('enrollName').value.trim();
    if(!name){alert('请输入姓名');return;}
    var btn=event.target;btn.disabled=true;btn.textContent='注册中...';
    fetch('/enroll?name='+encodeURIComponent(name)).then(r=>r.json()).then(d=>{
        document.getElementById('enrollStatus').textContent=d.message;
        btn.disabled=false;btn.textContent='开始注册';
        if(d.success) loadFaces();
    });
}

function deleteFace(id){
    if(!confirm('确认删除?'))return;
    fetch('/delete?id='+id).then(r=>r.json()).then(d=>{
        log(d.message);
        loadFaces();
    });
}

function loadFaces(){
    fetch('/list').then(r=>r.json()).then(d=>{
        var el=document.getElementById('faceList');
        if(!d.faces||d.faces.length==0){el.innerHTML='<p style="color:#64748b">暂无注册人脸</p>';return;}
        var html='';
        d.faces.forEach(function(f){
            html+='<div class="face-item"><span>ID:'+f.id+' - '+f.name+'</span><span class="del" onclick="deleteFace('+f.id+')">删除</span></div>';
        });
        el.innerHTML=html;
    });
}

setInterval(function(){document.getElementById('preview').src='/capture?'+Date.now()},2000);
loadFaces();
</script>
</body>
</html>
)rawliteral";

// ============================================================
// Web 路由
// ============================================================

static void handleRoot() {
    server.send(200, "text/html; charset=utf-8", INDEX_HTML);
}

static void handleCapture() {
    if (camera_capture_jpeg(jpeg_buf, &jpeg_len, JPEG_BUF_SIZE)) {
        server.sendHeader("Access-Control-Allow-Origin", "*");
        server.send_P(200, "image/jpeg", (const char*)jpeg_buf, jpeg_len);
    } else {
        server.send(500, "text/plain", "Camera error");
    }
}

static void handleEnroll() {
    if (!server.hasArg("name")) {
        server.send(400, "application/json", "{\"success\":false,\"message\":\"Missing name\"}");
        return;
    }

    String name = server.arg("name");
    enroll_name = name;
    enroll_count = 0;
    enroll_feat_dim = 0;
    enroll_mode = true;

    server.send(200, "application/json",
        "{\"success\":true,\"message\":\"Registration started for " + name +
        ". ESP32 will capture 3 photos in the next few seconds.\"}");
}

static void handleDelete() {
    if (!server.hasArg("id")) {
        server.send(400, "application/json", "{\"success\":false,\"message\":\"Missing id\"}");
        return;
    }
    int id = server.arg("id").toInt();
    bool ok = face_db_delete(id);
    String json = "{\"success\":" + String(ok ? "true" : "false") +
                  ",\"message\":\"" + String(ok ? "Deleted" : "Failed") + "\"}";
    server.send(200, "application/json", json);
}

static void handleList() {
    int ids[MAX_ENROLLED_FACES];
    int count = face_db_load_ids(ids, MAX_ENROLLED_FACES);

    String json = "{\"faces\":[";
    for (int i = 0; i < count; i++) {
        if (i > 0) json += ",";
        json += "{\"id\":" + String(ids[i]) +
                ",\"name\":\"User" + String(ids[i]) + "\"}";
    }
    json += "]}";
    server.send(200, "application/json", json);
}

static void handleStatus() {
    int ids[MAX_ENROLLED_FACES];
    int count = face_db_load_ids(ids, MAX_ENROLLED_FACES);
    String json = "{";
    json += "\"faces\":" + String(count);
    json += ",\"free_heap\":" + String(ESP.getFreeHeap());
    json += ",\"wifi_rssi\":" + String(WiFi.RSSI());
    json += "}";
    server.send(200, "application/json", json);
}

/**
 * 启动 Web 服务器（AP 模式）
 */
static void web_start_ap() {
    WiFi.mode(WIFI_AP);
    WiFi.softAP(AP_SSID, AP_PASSWORD);
    Serial.printf("[WEB] AP started: %s (password: %s)\n", AP_SSID, AP_PASSWORD);
    Serial.printf("[WEB] Open http://192.168.4.1 in browser\n");

    server.on("/", handleRoot);
    server.on("/capture", handleCapture);
    server.on("/enroll", handleEnroll);
    server.on("/delete", handleDelete);
    server.on("/list", handleList);
    server.on("/status", handleStatus);
    server.begin();
    Serial.println("[WEB] Server started");
}

/**
 * 启动 Web 服务器（STA 模式，连接校园网后也可访问管理页面）
 */
static void web_start_sta() {
    server.on("/", handleRoot);
    server.on("/capture", handleCapture);
    server.on("/enroll", handleEnroll);
    server.on("/delete", handleDelete);
    server.on("/list", handleList);
    server.on("/status", handleStatus);
    server.begin();
    Serial.printf("[WEB] Server at http://%s\n", WiFi.localIP().toString().c_str());
}

/**
 * 处理 Web 请求 (在 loop 中调用)
 */
static void web_loop() {
    server.handleClient();
}

#endif
