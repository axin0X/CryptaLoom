/* Benchmark held-out sample: OpenSSL EVP cipher / derive (synthetic, Apache-2.0). */
#include <openssl/evp.h>
#include <stddef.h>

int seal_record(const unsigned char *key, const unsigned char *iv,
                const unsigned char *in, int in_len,
                unsigned char *out, int *out_len, int *final_len)
{
    EVP_CIPHER_CTX *ctx = EVP_CIPHER_CTX_new();
    if (EVP_EncryptInit_ex(ctx, EVP_aes_256_gcm(), NULL, key, iv) != 1) {
        return 0;
    }
    if (EVP_EncryptUpdate(ctx, out, out_len, in, in_len) != 1) {
        return 0;
    }
    return EVP_EncryptFinal_ex(ctx, out + *out_len, final_len);
}

int open_record(const unsigned char *key, const unsigned char *iv,
                const unsigned char *in, int in_len,
                unsigned char *out, int *out_len, int *final_len)
{
    EVP_CIPHER_CTX *ctx = EVP_CIPHER_CTX_new();
    if (EVP_DecryptInit_ex(ctx, EVP_aes_256_gcm(), NULL, key, iv) != 1) {
        return 0;
    }
    if (EVP_DecryptUpdate(ctx, out, out_len, in, in_len) != 1) {
        return 0;
    }
    return EVP_DecryptFinal_ex(ctx, out + *out_len, final_len);
}

int agree_shared(EVP_PKEY *priv, EVP_PKEY *peer,
                 unsigned char *secret, size_t *secret_len)
{
    EVP_PKEY_CTX *ctx = EVP_PKEY_CTX_new(priv, NULL);
    if (EVP_PKEY_derive_init(ctx) != 1) {
        return 0;
    }
    if (EVP_PKEY_derive_set_peer(ctx, peer) != 1) {
        return 0;
    }
    return EVP_PKEY_derive(ctx, secret, secret_len);
}

int generate_key(EVP_PKEY_CTX *ctx, EVP_PKEY **pkey)
{
    if (EVP_PKEY_keygen_init(ctx) != 1) {
        return 0;
    }
    return EVP_PKEY_keygen(ctx, pkey);
}
