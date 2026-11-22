/* Positive fixtures for the GmSSL 3.x SM2/SM3/SM4 rules.
 *
 * Symbols follow include/gmssl/{sm2,sm3,sm4}.h of the GmSSL 3.x tree. Skeleton
 * code only: nothing is compiled and no key material is present.
 */
#include <gmssl/sm2.h>
#include <gmssl/sm3.h>
#include <gmssl/sm4.h>

int sm2_signature_detached(const SM2_KEY *key, const uint8_t dgst[32],
                           uint8_t *sig, size_t *siglen)
{
    return sm2_sign(key, dgst, sig, siglen);
}

int sm2_signature_stream(const SM2_KEY *key, const uint8_t *data, size_t datalen,
                         uint8_t *sig, size_t *siglen)
{
    SM2_SIGN_CTX ctx;
    sm2_sign_init(&ctx, key, SM2_DEFAULT_ID, SM2_DEFAULT_ID_LENGTH);
    sm2_sign_update(&ctx, data, datalen);
    return sm2_sign_finish(&ctx, sig, siglen);
}

int sm2_low_level_sign(const SM2_KEY *key, const uint8_t dgst[32], SM2_SIGNATURE *sig)
{
    return sm2_do_sign(key, dgst, sig);
}

int sm2_verification(const SM2_KEY *key, const uint8_t dgst[32],
                     const uint8_t *sig, size_t siglen)
{
    return sm2_verify(key, dgst, sig, siglen);
}

int sm2_stream_verification(const SM2_KEY *key, const uint8_t *data, size_t datalen,
                            const uint8_t *sig, size_t siglen)
{
    SM2_SIGN_CTX ctx;
    sm2_verify_init(&ctx, key, SM2_DEFAULT_ID, SM2_DEFAULT_ID_LENGTH);
    sm2_verify_update(&ctx, data, datalen);
    return sm2_verify_finish(&ctx, sig, siglen);
}

int sm2_low_level_verify(const SM2_KEY *key, const uint8_t dgst[32],
                         const SM2_SIGNATURE *sig)
{
    return sm2_do_verify(key, dgst, sig);
}

int sm2_encrypt_message(const SM2_KEY *key, const uint8_t *in, size_t inlen,
                        uint8_t *out, size_t *outlen)
{
    return sm2_encrypt(key, in, inlen, out, outlen);
}

int sm2_encrypt_der(const SM2_KEY *key, const uint8_t *in, size_t inlen,
                    SM2_CIPHERTEXT *out)
{
    return sm2_do_encrypt(key, in, inlen, out);
}

int sm2_encrypt_with_flags(const SM2_KEY *key, const uint8_t *in, size_t inlen,
                           uint8_t *out, size_t *outlen)
{
    return sm2_encrypt_ex(key, 0, in, inlen, out, outlen);
}

int sm2_decrypt_message(const SM2_KEY *key, const SM2_CIPHERTEXT *in,
                        uint8_t *out, size_t *outlen)
{
    return sm2_do_decrypt(key, in, out, outlen);
}

void sm3_digest(const uint8_t *data, size_t datalen, uint8_t dgst[32])
{
    SM3_CTX ctx;
    sm3_init(&ctx);
    sm3_update(&ctx, data, datalen);
    sm3_finish(&ctx, dgst);
}

void sm3_mac(const uint8_t *key, size_t keylen, const uint8_t *data, size_t datalen,
             uint8_t mac[32])
{
    SM3_HMAC_CTX ctx;
    sm3_hmac_init(&ctx, key, keylen);
    sm3_hmac_update(&ctx, data, datalen);
    sm3_hmac_finish(&ctx, mac);
}

void sm4_encrypt_block(const uint8_t raw_key[16], const uint8_t in[16], uint8_t out[16])
{
    SM4_KEY key;
    sm4_set_encrypt_key(&key, raw_key);
    sm4_encrypt(&key, in, out);
}

void sm4_decrypt_block(const uint8_t raw_key[16], const uint8_t in[16], uint8_t out[16])
{
    SM4_KEY key;
    sm4_set_decrypt_key(&key, raw_key);
    sm4_encrypt(&key, in, out);
}

void sm4_cbc_encrypt(const SM4_KEY *key, uint8_t iv[16], const uint8_t *in,
                     size_t nblocks, uint8_t *out)
{
    sm4_cbc_encrypt_blocks(key, iv, in, nblocks, out);
}

void sm4_cbc_decrypt(const SM4_KEY *key, uint8_t iv[16], const uint8_t *in,
                     size_t nblocks, uint8_t *out)
{
    sm4_cbc_decrypt_blocks(key, iv, in, nblocks, out);
}

int sm3_password_kdf(const char *password, size_t password_len, const uint8_t *salt,
                     size_t salt_len, size_t iterations, uint8_t *out, size_t out_len)
{
    return sm3_pbkdf2(password, password_len, salt, salt_len, iterations, out_len, out);
}
