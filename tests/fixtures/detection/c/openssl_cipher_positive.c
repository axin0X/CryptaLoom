/* Positive fixtures for the OpenSSL symmetric cipher rules. */
#include <openssl/evp.h>

int encrypt_aes_gcm(EVP_CIPHER_CTX *ctx, const unsigned char *key,
                    const unsigned char *iv, const unsigned char *in,
                    int in_len, unsigned char *out, int *out_len)
{
    int len = 0;
    EVP_EncryptInit_ex(ctx, EVP_aes_256_gcm(), NULL, key, iv);
    EVP_EncryptUpdate(ctx, out, &len, in, in_len);
    return EVP_EncryptFinal_ex(ctx, out + len, out_len);
}

int decrypt_aes_gcm(EVP_CIPHER_CTX *ctx, const unsigned char *key,
                    const unsigned char *iv, const unsigned char *in,
                    int in_len, unsigned char *out, int *out_len)
{
    EVP_DecryptInit_ex(ctx, EVP_aes_256_gcm(), NULL, key, iv);
    EVP_DecryptUpdate(ctx, out, out_len, in, in_len);
    return EVP_DecryptFinal_ex(ctx, out, out_len);
}

int encrypt_with_ex2(EVP_CIPHER_CTX *ctx)
{
    return EVP_EncryptInit_ex2(ctx, EVP_aes_128_cbc(), NULL, NULL);
}

int decrypt_with_ex2(EVP_CIPHER_CTX *ctx)
{
    return EVP_DecryptInit_ex2(ctx, EVP_aes_128_cbc(), NULL, NULL);
}
