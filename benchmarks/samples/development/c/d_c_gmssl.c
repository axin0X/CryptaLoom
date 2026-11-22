/* Benchmark sample: GmSSL SM2 / SM3 / SM4 (synthetic, Apache-2.0). */
#include <gmssl/sm2.h>
#include <gmssl/sm3.h>
#include <gmssl/sm4.h>
#include <stddef.h>
#include <stdint.h>

int sm3_digest(const uint8_t *msg, size_t msg_len, uint8_t out[32])
{
    SM3_CTX ctx;
    sm3_init(&ctx);
    sm3_update(&ctx, msg, msg_len);
    sm3_finish(&ctx, out);
    return 1;
}

int sm3_mac(const uint8_t *key, size_t key_len,
            const uint8_t *msg, size_t msg_len, uint8_t out[32])
{
    SM3_HMAC_CTX ctx;
    sm3_hmac_init(&ctx, key, key_len);
    sm3_hmac_update(&ctx, msg, msg_len);
    sm3_hmac_finish(&ctx, out);
    return 1;
}

int sm2_sign_message(const SM2_KEY *key, const uint8_t *msg, size_t msg_len,
                     uint8_t *sig, size_t *sig_len)
{
    SM2_SIGN_CTX ctx;
    if (sm2_sign_init(&ctx, key, SM2_DEFAULT_ID, SM2_DEFAULT_ID_LENGTH) != 1) {
        return 0;
    }
    sm2_sign_update(&ctx, msg, msg_len);
    return sm2_sign_finish(&ctx, sig, sig_len);
}

int sm2_verify_message(const SM2_KEY *key, const uint8_t *msg, size_t msg_len,
                       const uint8_t *sig, size_t sig_len)
{
    SM2_SIGN_CTX ctx;
    sm2_verify_init(&ctx, key, SM2_DEFAULT_ID, SM2_DEFAULT_ID_LENGTH);
    sm2_verify_update(&ctx, msg, msg_len);
    return sm2_verify_finish(&ctx, sig, sig_len);
}

int sm2_seal(const SM2_KEY *key, const uint8_t *in, size_t in_len,
             uint8_t *out, size_t *out_len)
{
    return sm2_encrypt(key, in, in_len, out, out_len);
}

int sm2_open(const SM2_KEY *key, const uint8_t *in, size_t in_len,
             uint8_t *out, size_t *out_len)
{
    return sm2_do_decrypt(key, in, in_len, out, out_len);
}

int sm4_cbc_seal(const uint8_t key[16], const uint8_t iv[16],
                 const uint8_t *in, size_t in_len,
                 uint8_t *out, size_t *out_len)
{
    SM4_KEY sm4_key;
    sm4_set_encrypt_key(&sm4_key, key);
    return sm4_cbc_padding_encrypt(&sm4_key, iv, in, in_len, out, out_len);
}

int sm4_cbc_open(const uint8_t key[16], const uint8_t iv[16],
                 const uint8_t *in, size_t in_len,
                 uint8_t *out, size_t *out_len)
{
    SM4_KEY sm4_key;
    sm4_set_decrypt_key(&sm4_key, key);
    return sm4_cbc_padding_decrypt(&sm4_key, iv, in, in_len, out, out_len);
}

int sm3_stretch(const char *pass, size_t pass_len,
                const uint8_t *salt, size_t salt_len,
                uint8_t *out, size_t out_len)
{
    return sm3_pbkdf2(pass, pass_len, salt, salt_len, 10000, out, out_len);
}
