/* Benchmark sample: two crypto libraries in one translation unit.
 * Synthetic, Apache-2.0. Boundary case for library attribution: each call
 * still has an unambiguous declaring library (mbedtls_* vs sodium/crypto_*).
 */
#include <mbedtls/sha256.h>
#include <mbedtls/gcm.h>
#include <sodium.h>
#include <stddef.h>
#include <stdint.h>

int mbedtls_digest(const uint8_t *msg, size_t msg_len, uint8_t out[32])
{
    return mbedtls_sha256_ret(msg, msg_len, out, 0);
}

int mbedtls_seal(mbedtls_gcm_context *ctx,
                 const uint8_t *iv, size_t iv_len,
                 const uint8_t *aad, size_t aad_len,
                 const uint8_t *in, size_t in_len,
                 uint8_t *out, uint8_t *tag, size_t tag_len)
{
    return mbedtls_gcm_encrypt(ctx, in_len, in, out, iv, iv_len,
                               aad, aad_len, tag, tag_len);
}

int sodium_seal(const uint8_t *msg, size_t msg_len,
                const uint8_t *nonce, const uint8_t *key,
                uint8_t *out, size_t *out_len)
{
    return crypto_aead_chacha20poly1305_encrypt(out, out_len, msg, msg_len,
                                                NULL, 0, NULL, nonce, key);
}

int sodium_sign(const uint8_t *msg, size_t msg_len,
                uint8_t *sig, const uint8_t *secret_key)
{
    unsigned long long sig_len = 0;
    int rc = crypto_sign_ed25519_detached(sig, &sig_len, msg, msg_len, secret_key);
    (void)sig_len;
    return rc;
}

int sodium_ready(void)
{
    return sodium_init();
}
