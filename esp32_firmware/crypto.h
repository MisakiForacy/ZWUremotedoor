/**
 * crypto.h - AES-128-CBC 加密 (兼容门禁 API)
 * 使用 ESP32 内置 mbedtls 硬件加速
 */
#ifndef CRYPTO_H
#define CRYPTO_H

#include <Arduino.h>
#include <mbedtls/aes.h>
#include <mbedtls/base64.h>

// PKCS7 填充
static String pkcs7_pad(const String& data, size_t block_size = 16) {
    size_t pad_len = block_size - (data.length() % block_size);
    String padded = data;
    for (size_t i = 0; i < pad_len; i++) {
        padded += (char)pad_len;
    }
    return padded;
}

static String pkcs7_unpad(const String& data) {
    if (data.length() == 0) return "";
    uint8_t pad_len = (uint8_t)data[data.length() - 1];
    if (pad_len == 0 || pad_len > 16) return data;
    return data.substring(0, data.length() - pad_len);
}

/**
 * AES-128-CBC 加密，返回 Base64
 */
static String aes_encrypt(const String& plaintext, const String& key, const String& iv) {
    String padded = pkcs7_pad(plaintext);
    size_t len = padded.length();

    uint8_t enc_buf[len];
    memset(enc_buf, 0, len);

    mbedtls_aes_context ctx;
    mbedtls_aes_init(&ctx);
    mbedtls_aes_setkey_enc(&ctx, (const uint8_t*)key.c_str(), 128);
    mbedtls_aes_crypt_cbc(&ctx, MBEDTLS_AES_ENCRYPT, len,
                          (uint8_t*)iv.c_str(),
                          (const uint8_t*)padded.c_str(), enc_buf);
    mbedtls_aes_free(&ctx);

    // Base64 编码
    size_t b64_len;
    mbedtls_base64_encode(nullptr, 0, &b64_len, enc_buf, len);
    uint8_t b64_buf[b64_len + 1];
    mbedtls_base64_encode(b64_buf, b64_len + 1, &b64_len, enc_buf, len);
    b64_buf[b64_len] = 0;

    return String((char*)b64_buf);
}

/**
 * AES-128-CBC 解密 (从 Base64)
 */
static String aes_decrypt(const String& b64_cipher, const String& key, const String& iv) {
    // Base64 解码
    size_t dec_len;
    mbedtls_base64_decode(nullptr, 0, &dec_len, (const uint8_t*)b64_cipher.c_str(), b64_cipher.length());
    if (dec_len == 0) return "";

    uint8_t dec_buf[dec_len];
    mbedtls_base64_decode(dec_buf, dec_len, &dec_len,
                          (const uint8_t*)b64_cipher.c_str(), b64_cipher.length());

    // AES 解密
    uint8_t plain_buf[dec_len];
    memset(plain_buf, 0, dec_len);

    mbedtls_aes_context ctx;
    mbedtls_aes_init(&ctx);
    mbedtls_aes_setkey_dec(&ctx, (const uint8_t*)key.c_str(), 128);
    mbedtls_aes_crypt_cbc(&ctx, MBEDTLS_AES_DECRYPT, dec_len,
                          (uint8_t*)iv.c_str(), dec_buf, plain_buf);
    mbedtls_aes_free(&ctx);

    String result((char*)plain_buf, dec_len);
    return pkcs7_unpad(result);
}

#endif
