/* Positive fixtures for the OpenSSL key agreement and public-key encryption
 * rules. */
#include <openssl/ecdh.h>
#include <openssl/evp.h>
#include <openssl/rsa.h>

int derive_shared_secret(EVP_PKEY_CTX *ctx, EVP_PKEY *peer,
                         unsigned char *secret, size_t *secret_len)
{
    EVP_PKEY_derive_init(ctx);
    EVP_PKEY_derive_set_peer(ctx, peer);
    return EVP_PKEY_derive(ctx, secret, secret_len);
}

int derive_ecdh_legacy(const EC_KEY *own, const EC_POINT *peer,
                       unsigned char *secret, size_t secret_len)
{
    return ECDH_compute_key(secret, secret_len, peer, own, NULL);
}

int encrypt_with_public_key(EVP_PKEY_CTX *ctx, unsigned char *out, size_t *out_len,
                            const unsigned char *in, size_t in_len)
{
    return EVP_PKEY_encrypt(ctx, out, out_len, in, in_len);
}

int decrypt_with_private_key(EVP_PKEY_CTX *ctx, unsigned char *out, size_t *out_len,
                             const unsigned char *in, size_t in_len)
{
    return EVP_PKEY_decrypt(ctx, out, out_len, in, in_len);
}

int rsa_encrypt_legacy(RSA *key, int padding, const unsigned char *in, int in_len,
                       unsigned char *out)
{
    return RSA_public_encrypt(in_len, in, out, key, padding);
}

int rsa_decrypt_legacy(RSA *key, int padding, const unsigned char *in, int in_len,
                       unsigned char *out)
{
    return RSA_private_decrypt(in_len, in, out, key, padding);
}
