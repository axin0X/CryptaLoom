/* Benchmark sample: OpenSSL HMAC / PBKDF2 / RNG (synthetic, Apache-2.0). */
#include <openssl/evp.h>
#include <openssl/hmac.h>
#include <openssl/rand.h>
#include <stddef.h>

unsigned char *mac_once(const unsigned char *key, size_t key_len,
                        const unsigned char *msg, size_t msg_len,
                        unsigned char *out, unsigned int *out_len)
{
    return HMAC(EVP_sha256(), key, (int)key_len, msg, msg_len, out, out_len);
}

int mac_stream(const unsigned char *key, size_t key_len,
               const unsigned char *msg, size_t msg_len,
               unsigned char *out, unsigned int *out_len)
{
    HMAC_CTX *ctx = HMAC_CTX_new();
    if (HMAC_Init_ex(ctx, key, (int)key_len, EVP_sha256(), NULL) != 1) {
        return 0;
    }
    HMAC_Update(ctx, msg, msg_len);
    return HMAC_Final(ctx, out, out_len);
}

int stretch(const char *pass, int pass_len,
            const unsigned char *salt, int salt_len,
            unsigned char *out)
{
    return PKCS5_PBKDF2_HMAC(pass, pass_len, salt, salt_len, 210000,
                             EVP_sha256(), 32, out);
}

int random_bytes(unsigned char *out, int out_len)
{
    return RAND_bytes(out, out_len);
}
