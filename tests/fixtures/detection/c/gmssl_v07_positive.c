/* Positive fixtures for the v0.7 GmSSL SM4 mode, SM9 and ZUC rules.
 *
 * Skeleton code only: no key material and nothing is compiled. Every symbol
 * declared by the v0.7 command-line implementation rules appears once.
 */
#include <gmssl/sm4.h>
#include <gmssl/sm9.h>
#include <gmssl/x509_cer.h>
#include <gmssl/zuc.h>

typedef struct {
    int opaque;
} SM9_SIGN_CTX;

typedef struct {
    int opaque;
} SM9_SIGN_KEY;

typedef struct {
    int opaque;
 } SM9_SIGN_MASTER_KEY;

typedef struct {
    int opaque;
} SM9_ENC_MASTER_KEY;

typedef struct {
    int opaque;
} SM9_ENC_KEY;

typedef struct {
    int opaque;
} SM9_Z256_POINT;

typedef struct {
    int opaque;
} ZUC_STATE;

typedef struct {
    int opaque;
} ZUC_MAC_CTX;

typedef struct {
    int opaque;
} ZUC256_MAC_CTX;

typedef struct {
    int opaque;
} X509_KEY;

typedef struct {
    int opaque;
 } X509_EXTENSIONS;

int sm4_mode_fixture(const SM4_KEY *key, uint8_t iv[16], const uint8_t *in,
                     uint8_t *out, size_t len)
{
    uint8_t tag[16] = {0};
    uint8_t buf[32] = {0};
    sm4_set_encrypt_key((SM4_KEY *)key, in);
    sm4_encrypt(key, in, out);
    sm4_encrypt_blocks(key, in, len, out);
    sm4_cbc_encrypt_blocks(key, iv, in, len, out);
    sm4_cbc_padding_encrypt(key, iv, in, len, buf, &len);
    sm4_ctr_encrypt(key, iv, in, len, out);
    sm4_cfb_encrypt(key, 16, iv, in, len, out);
    sm4_ofb_encrypt(key, iv, in, len, out);
    sm4_xts_encrypt(key, key, iv, in, len, out);
    sm4_gcm_encrypt(key, iv, 12, NULL, 0, in, len, out, 16, tag);
    sm4_ccm_encrypt(key, iv, 7, NULL, 0, in, len, out, 16, tag);
    sm4_gcm_decrypt(key, iv, 12, NULL, 0, in, len, tag, 16, out);
    sm4_ccm_decrypt(key, iv, 7, NULL, 0, in, len, tag, 16, out);
    sm4_set_decrypt_key((SM4_KEY *)key, in);
    sm4_cbc_decrypt_blocks(key, iv, in, len, out);
    sm4_cbc_padding_decrypt(key, iv, in, len, buf, &len);
    sm4_cfb_decrypt(key, 16, iv, in, len, out);
    sm4_xts_decrypt(key, key, iv, in, len, out);
    return 0;
}

int sm9_sign_fixture(const SM9_SIGN_KEY *key, const SM9_SIGN_MASTER_KEY *master,
                     const char *id, SM9_SIGN_CTX *ctx, uint8_t *sig,
                     size_t *siglen, SM9_Z256_POINT *point, uint8_t *sk)
{
    sm9_sign_init(ctx);
    sm9_sign_update(ctx, (const uint8_t *)id, 4);
    sm9_sign_finish(ctx, key, sig, siglen);
    return sm9_do_sign(key, (const void *)ctx, (void *)sig);
}

int sm9_verify_fixture(const SM9_SIGN_MASTER_KEY *master, const char *id,
                        SM9_SIGN_CTX *ctx, const uint8_t *sig, size_t siglen)
{
    sm9_verify_init(ctx);
    sm9_verify_update(ctx, (const uint8_t *)id, 4);
    sm9_verify_finish(ctx, sig, siglen, master, id, 4);
    return sm9_do_verify(master, id, 4, (const void *)ctx, (const void *)sig);
}

int sm9_cipher_fixture(const SM9_ENC_MASTER_KEY *master, const SM9_ENC_KEY *key,
                       const char *id, const uint8_t *in, uint8_t *out,
                       size_t *outlen, SM9_Z256_POINT *point, uint8_t *kbuf)
{
    int ret = sm9_encrypt(master, id, 4, in, 16, out, outlen);
    ret += sm9_do_encrypt(master, id, 4, in, 16, point, out, kbuf);
    ret += sm9_decrypt(key, id, 4, out, 16, in, outlen);
    ret += sm9_do_decrypt(key, id, 4, point, out, 16, kbuf, in);
    ret += sm9_kem_encrypt(master, id, 4, 16, kbuf, point);
    ret += sm9_kem_decrypt(key, id, 4, point, 16, kbuf);
    return ret;
}

int sm9_exchange_fixture(const SM9_ENC_MASTER_KEY *master, const SM9_ENC_KEY *key,
                         const char *id, const char *peer_id, int initiator,
                         const SM9_Z256_POINT *peer_r, uint8_t *sk)
{
    int ret = sm9_key_exchange(initiator, master, key, id, 4, peer_id, 4,
                               (const void *)peer_r, peer_r, peer_r, 16, sk);
    ret += sm9_key_exchange_compute_confirm(initiator, master, key, id, 4,
                                            peer_id, 4, (const void *)peer_r,
                                            peer_r, peer_r, sk);
    ret += sm9_key_exchange_verify_confirm(initiator, master, key, id, 4,
                                           peer_id, 4, (const void *)peer_r,
                                           peer_r, peer_r, sk);
    ret += sm9_exch_step_1A(master, peer_id, 4, (SM9_Z256_POINT *)peer_r,
                            (void *)sk);
    ret += sm9_exch_step_1B(master, id, 4, peer_id, 4, key, peer_r,
                            (SM9_Z256_POINT *)peer_r, sk, 16);
    ret += sm9_exch_step_2A(master, id, 4, peer_id, 4, key, (const void *)peer_r,
                            peer_r, peer_r, sk, 16);
    return ret;
}

void zuc_encrypt_fixture(const uint8_t key[16], const uint8_t iv[16],
                         const uint8_t *in, uint8_t *out, size_t len,
                         ZUC_STATE *state)
{
    zuc_init(state, key, iv);
    zuc_generate_keystream(state, len, (uint32_t *)out);
    (void)zuc_generate_keyword(state);
    zuc_encrypt(state, in, len, out);
    (void)zuc_encrypt_init((ZUC_STATE *)state, key, iv);
    (void)zuc_encrypt_update((ZUC_STATE *)state, in, len, out, &len);
    (void)zuc_encrypt_finish((ZUC_STATE *)state, out, &len);
    zuc_eea_encrypt((const uint32_t *)in, (uint32_t *)out, len, key, 0, 0, 0);
    zuc256_init(state, key, iv);
    zuc256_generate_keystream(state, len, (uint32_t *)out);
    (void)zuc256_generate_keyword(state);
}

void zuc_mac_fixture(const uint8_t key[16], const uint8_t iv[16],
                     const uint8_t *in, void *out, ZUC_MAC_CTX *ctx,
                     ZUC256_MAC_CTX *ctx256)
{
    zuc_mac_init(ctx, key, iv);
    zuc_mac_update(ctx, in, 16);
    zuc_mac_finish(ctx, in, 128, (uint8_t *)out);
    (void)zuc_eia_generate_mac((const uint32_t *)in, 128, key, 0, 0, 0);
    zuc256_mac_init(ctx256, key, iv, 128);
    zuc256_mac_update(ctx256, in, 16);
    zuc256_mac_finish(ctx256, in, 128, (uint8_t *)out);
}

void x509_fixture(const char *path, const uint8_t *in, size_t inlen,
                  X509_KEY *key, uint8_t *buf, size_t *buflen)
{
    (void)x509_cert_new_from_file(buf, buflen, path);
    (void)x509_certs_new_from_file(buf, buflen, path);
    (void)x509_cert_get_details(in, inlen, NULL, NULL, NULL, NULL, 0, 0,
                                NULL, NULL, key, NULL, NULL, NULL, NULL, NULL,
                                NULL, NULL);
    (void)x509_certs_verify_tlcp(in, inlen, 0, NULL, 0, NULL, 0, NULL, 0, 0, NULL);
}
