/* Benchmark held-out sample: wolfSSL + Mbed TLS in one file (synthetic, Apache-2.0). */
#include <wolfssl/wolfcrypt/ed25519.h>
#include <wolfssl/wolfcrypt/random.h>
#include <mbedtls/ecdsa.h>
#include <mbedtls/ctr_drbg.h>
#include <stddef.h>
#include <stdint.h>

int wolf_sign(ed25519_key *key, const uint8_t *msg, size_t msg_len,
              uint8_t *sig, size_t *sig_len)
{
    word32 len = (word32)*sig_len;
    int rc = wc_ed25519_sign_msg(msg, (word32)msg_len, sig, &len, key);
    *sig_len = len;
    return rc;
}

int wolf_verify(ed25519_key *key, const uint8_t *msg, size_t msg_len,
                const uint8_t *sig, size_t sig_len, int *ok)
{
    return wc_ed25519_verify_msg(sig, (word32)sig_len, msg, (word32)msg_len,
                                 ok, key);
}

int wolf_random(WC_RNG *rng, uint8_t *out, size_t out_len)
{
    return wc_RNG_GenerateBlock(rng, out, (word32)out_len);
}

int mbedtls_sign(mbedtls_ecdsa_context *ctx,
                 const uint8_t *digest, size_t digest_len,
                 uint8_t *sig, size_t *sig_len)
{
    return mbedtls_ecdsa_write_signature(ctx, MBEDTLS_MD_SHA256,
                                         digest, digest_len,
                                         sig, sig_len, NULL, NULL);
}

int mbedtls_random(mbedtls_ctr_drbg_context *ctx, uint8_t *out, size_t out_len)
{
    return mbedtls_ctr_drbg_random(ctx, out, out_len);
}
