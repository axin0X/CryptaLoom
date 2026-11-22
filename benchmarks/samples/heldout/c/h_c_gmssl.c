/* Benchmark held-out sample: GmSSL SM2 exchange / SM4 CTR (synthetic, Apache-2.0). */
#include <gmssl/sm2.h>
#include <gmssl/sm3.h>
#include <gmssl/sm4.h>
#include <stddef.h>
#include <stdint.h>

int sm2_agree(const SM2_KEY *key, const SM2_POINT *peer,
              SM2_POINT *shared)
{
    return sm2_do_ecdh(key, peer, shared);
}

int sm2_exchange(const SM2_KEY *key, const SM2_KEY *peer_key,
                 const uint8_t *peer_id, size_t peer_id_len,
                 uint8_t *shared, size_t *shared_len)
{
    return sm2_key_exchange(key, peer_key, peer_id, peer_id_len,
                            shared, shared_len);
}

int sm4_ctr_seal(const uint8_t key[16], uint8_t iv[16],
                 const uint8_t *in, size_t in_len, uint8_t *out)
{
    SM4_KEY sm4_key;
    sm4_set_encrypt_key(&sm4_key, key);
    return sm4_ctr_encrypt(&sm4_key, iv, in, in_len, out);
}

int sm3_chain(const uint8_t *a, size_t a_len,
              const uint8_t *b, size_t b_len, uint8_t out[32])
{
    SM3_CTX ctx;
    sm3_init(&ctx);
    sm3_update(&ctx, a, a_len);
    sm3_update(&ctx, b, b_len);
    sm3_finish(&ctx, out);
    return 1;
}

int sm2_direct_sign(const SM2_KEY *key, const uint8_t *digest,
                    uint8_t *sig, size_t *sig_len)
{
    return sm2_do_sign(key, digest, sig, sig_len);
}
