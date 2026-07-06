/**
 * face_engine.h - 人脸检测 + 识别引擎
 * 基于 ESP-WHO (esp-face) 库
 *
 * 依赖库安装 (Arduino IDE):
 *   https://github.com/espressif/esp-who.git
 *   或 PlatformIO: lib_deps = espressif/esp-who
 *
 * 人脸库存储: NVS (非易失性存储)
 *   最多 MAX_ENROLLED_FACES 个人脸
 */
#ifndef FACE_ENGINE_H
#define FACE_ENGINE_H

#include <Arduino.h>
#include <Preferences.h>  // NVS 存储

// ============================================================
// ESP-WHO 头文件
// ============================================================
extern "C" {
#include "esp_face_detection.h"
#include "esp_face_recognition.h"
}

// 需要 ESP-WHO 中的模型文件 (在编译时链接):
//   dl_lib_coef 或 sdkconfig 中启用

// ============================================================
// 人脸库管理 (NVS)
// ============================================================
static Preferences face_prefs;

/**
 * 加载所有人脸 ID 到内存
 * @param ids     输出: 已注册的 ID 数组
 * @param max_ids 最大数量
 * @return        实际数量
 */
static int face_db_load_ids(int* ids, int max_ids) {
    face_prefs.begin("faces", true);  // read-only

    // 读取 ID 列表 (以逗号分隔的字符串)
    String id_list = face_prefs.getString("id_list", "");
    face_prefs.end();

    if (id_list.length() == 0) return 0;

    int count = 0;
    int start = 0;
    while (count < max_ids) {
        int comma = id_list.indexOf(',', start);
        String id_str;
        if (comma >= 0) {
            id_str = id_list.substring(start, comma);
            start = comma + 1;
        } else {
            id_str = id_list.substring(start);
            if (id_str.length() > 0 && count < max_ids) {
                ids[count++] = id_str.toInt();
            }
            break;
        }
        if (id_str.length() > 0 && count < max_ids) {
            ids[count++] = id_str.toInt();
        }
    }
    return count;
}

/**
 * 保存人脸 ID 列表
 */
static void face_db_save_ids(int* ids, int count) {
    face_prefs.begin("faces", false);  // read-write
    String id_list = "";
    for (int i = 0; i < count; i++) {
        if (i > 0) id_list += ",";
        id_list += String(ids[i]);
    }
    face_prefs.putString("id_list", id_list);

    // 保存数量
    face_prefs.putInt("count", count);
    face_prefs.end();
}

/**
 * 添加一个人脸 ID
 */
static int face_db_add() {
    int ids[MAX_ENROLLED_FACES];
    int count = face_db_load_ids(ids, MAX_ENROLLED_FACES);

    if (count >= MAX_ENROLLED_FACES) {
        Serial.println("[FACE] Database full!");
        return -1;
    }

    // 找下一个可用 ID
    int next_id = 1;
    bool used;
    do {
        used = false;
        for (int i = 0; i < count; i++) {
            if (ids[i] == next_id) { used = true; next_id++; break; }
        }
    } while (used);

    ids[count] = next_id;
    face_db_save_ids(ids, count + 1);
    Serial.printf("[FACE] Added ID %d (total: %d)\n", next_id, count + 1);
    return next_id;
}

/**
 * 删除一个人脸 ID
 */
static bool face_db_delete(int id) {
    int ids[MAX_ENROLLED_FACES];
    int count = face_db_load_ids(ids, MAX_ENROLLED_FACES);

    int found = -1;
    for (int i = 0; i < count; i++) {
        if (ids[i] == id) { found = i; break; }
    }
    if (found < 0) return false;

    // 删除对应的特征数据
    face_prefs.begin("faces", false);
    char key[16];
    snprintf(key, sizeof(key), "feat_%d", id);
    face_prefs.remove(key);
    face_prefs.end();

    // 从列表中移除
    for (int i = found; i < count - 1; i++) {
        ids[i] = ids[i + 1];
    }
    face_db_save_ids(ids, count - 1);
    Serial.printf("[FACE] Deleted ID %d\n", id);
    return true;
}

/**
 * 保存人脸特征向量
 */
static bool face_db_save_features(int id, const float* features, int feat_len) {
    face_prefs.begin("faces", false);

    char key[16];
    snprintf(key, sizeof(key), "feat_%d", id);

    // 将 float 数组转为字节数组存储
    uint8_t* bytes = (uint8_t*)features;
    face_prefs.putBytes(key, bytes, feat_len * sizeof(float));
    face_prefs.end();

    Serial.printf("[FACE] Saved features for ID %d (%d floats)\n", id, feat_len);
    return true;
}

/**
 * 加载人脸特征向量
 * @return 特征维度 (0 = 未找到)
 */
static int face_db_load_features(int id, float* features, int max_len) {
    face_prefs.begin("faces", true);

    char key[16];
    snprintf(key, sizeof(key), "feat_%d", id);

    size_t len = face_prefs.getBytes(key, features, max_len * sizeof(float));
    face_prefs.end();

    if (len == 0) return 0;
    return len / sizeof(float);
}

// ============================================================
// 人脸检测 + 识别
// ============================================================

// 全局句柄 (初始化一次)
static dl_matrix3du_t *aligned_face = nullptr;
static face_detection_handle_t detector = nullptr;
static face_recognition_handle_t recognizer = nullptr;

/**
 * 初始化人脸引擎
 * @return 是否成功
 */
static bool face_engine_init() {
    // 分配对齐缓存 (用于人脸对齐)
    aligned_face = dl_matrix3du_alloc(1, 112, 112, 3);
    if (!aligned_face) {
        Serial.println("[FACE] Failed to allocate aligned buffer");
        return false;
    }

    // 初始化检测器
    detector = dl_face_detection_init();
    if (!detector) {
        Serial.println("[FACE] Face detector init failed!");
        return false;
    }

    // 初始化识别器
    recognizer = dl_face_recognition_init();
    if (!recognizer) {
        Serial.println("[FACE] Face recognizer init failed!");
        return false;
    }

    // 加载已注册人脸数
    int ids[MAX_ENROLLED_FACES];
    int count = face_db_load_ids(ids, MAX_ENROLLED_FACES);
    Serial.printf("[FACE] Engine ready. %d face(s) enrolled.\n", count);
    return true;
}

/**
 * 从 RGB888 图像检测人脸
 * @param rgb_data  RGB888 像素数据
 * @param width     图像宽度
 * @param height    图像高度
 * @param[out] boxes 检测到的人脸框 (最多 5 个)
 * @return          检测到的人脸数
 */
static int face_detect(uint8_t* rgb_data, int width, int height,
                       dl_detect_result_t* boxes, int max_boxes) {
    if (!detector) return 0;

    // 将 RGB888 转为 dl_matrix3du_t
    dl_matrix3du_t *input = dl_matrix3du_alloc(1, width, height, 3);
    if (!input) return 0;

    // 复制像素数据 (去除 padding)
    for (int y = 0; y < height; y++) {
        memcpy(input->item + y * input->stride,
               rgb_data + y * width * 3, width * 3);
    }

    // 人脸检测
    int count = 0;
    box_array_t *detected = dl_face_detection(detector, input);
    if (detected) {
        count = min(detected->len, max_boxes);
        for (int i = 0; i < count; i++) {
            boxes[i].score = detected->score[i];
            boxes[i].box[0] = detected->box[i][0];  // left
            boxes[i].box[1] = detected->box[i][1];  // top
            boxes[i].box[2] = detected->box[i][2];  // right
            boxes[i].box[3] = detected->box[i][3];  // bottom
        }
        dl_lib_free(detected);
    }

    dl_matrix3du_free(input);
    return count;
}

/**
 * 从人脸区域提取特征向量 (用于注册或识别)
 * @param rgb_data  完整的 RGB888 图像
 * @param width     图像宽度
 * @param height    图像高度
 * @param box       人脸框
 * @param[out] features 输出: 特征向量 (需分配 512 floats)
 * @return          特征维度 (0 = 失败)
 */
static int face_extract_features(uint8_t* rgb_data, int width, int height,
                                  dl_detect_result_t* box,
                                  float* features, int max_dim) {
    if (!recognizer) return 0;

    // 裁剪并对齐人脸
    // ESP-WHO 的人脸对齐: 检测关键点 -> 仿射变换 -> 112x112
    int left   = box->box[0];
    int top    = box->box[1];
    int right  = box->box[2];
    int bottom = box->box[3];

    // 扩展边距
    int w = right - left;
    int h = bottom - top;
    left   = max(0, left - w / 4);
    right  = min(width - 1, right + w / 4);
    top    = max(0, top - h / 4);
    bottom = min(height - 1, bottom + h / 4);

    // 裁剪人脸 ROI
    int crop_w = right - left;
    int crop_h = bottom - top;
    if (crop_w <= 0 || crop_h <= 0) return 0;

    // 将 RGB888 ROI 填充到对齐矩阵 (简单缩放到 112x112)
    for (int y = 0; y < 112; y++) {
        int src_y = top + y * crop_h / 112;
        if (src_y >= height) src_y = height - 1;
        for (int x = 0; x < 112; x++) {
            int src_x = left + x * crop_w / 112;
            if (src_x >= width) src_x = width - 1;
            int src_idx = (src_y * width + src_x) * 3;
            int dst_idx = (y * 112 + x) * 3;
            aligned_face->item[dst_idx + 0] = rgb_data[src_idx + 0];
            aligned_face->item[dst_idx + 1] = rgb_data[src_idx + 1];
            aligned_face->item[dst_idx + 2] = rgb_data[src_idx + 2];
        }
    }

    // 提取特征
    dl_matrix3du_t *feat = dl_face_recognition(recognizer, aligned_face);
    if (!feat) return 0;

    int dim = min(feat->c, max_dim);
    for (int i = 0; i < dim; i++) {
        features[i] = feat->item[i];
    }

    dl_matrix3du_free(feat);
    return dim;
}

/**
 * 计算两个特征向量的欧氏距离
 */
static float face_feature_distance(const float* f1, const float* f2, int dim) {
    float sum = 0;
    for (int i = 0; i < dim; i++) {
        float d = f1[i] - f2[i];
        sum += d * d;
    }
    return sqrt(sum);
}

/**
 * 在已注册人脸库中查找匹配
 * @param features  待查询的特征向量
 * @param feat_dim  特征维度
 * @return          匹配到的 ID，-1 表示未匹配
 */
static int face_find_match(const float* features, int feat_dim) {
    int ids[MAX_ENROLLED_FACES];
    int count = face_db_load_ids(ids, MAX_ENROLLED_FACES);

    float stored[512];
    int best_id = -1;
    float best_dist = 999.0f;

    for (int i = 0; i < count; i++) {
        int dim = face_db_load_features(ids[i], stored, 512);
        if (dim != feat_dim) continue;

        float dist = face_feature_distance(features, stored, dim);
        Serial.printf("[FACE] ID %d: distance = %.4f\n", ids[i], dist);

        if (dist < best_dist && dist < MATCH_THRESHOLD) {
            best_dist = dist;
            best_id = ids[i];
        }
    }

    if (best_id > 0) {
        Serial.printf("[FACE] MATCH: ID %d (distance=%.4f)\n", best_id, best_dist);
    }
    return best_id;
}

/**
 * 释放人脸引擎资源 (进入低功耗前调用)
 */
static void face_engine_deinit() {
    if (aligned_face) { dl_matrix3du_free(aligned_face); aligned_face = nullptr; }
    if (detector) { dl_face_detection_free(detector); detector = nullptr; }
    if (recognizer) { dl_face_recognition_free(recognizer); recognizer = nullptr; }
    Serial.println("[FACE] Engine deinitialized");
}

#endif
