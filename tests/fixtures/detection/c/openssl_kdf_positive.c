/* Positive fixtures for the OpenSSL key derivation and CSPRNG rules. */
#include <openssl/evp.h>
#include <openssl/rand.h>

int derive_from_password(const char *password, int password_len,
                         const unsigned char *salt, int iterations,
                         unsigned char *out, int out_len)
{
    return PKCS5_PBKDF2_HMAC(password, password_len, salt, 16, iterations,
                             EVP_sha256(), out_len, out);
}

int derive_legacy(const char *password, int password_len,
                  const unsigned char *salt, int iterations,
                  unsigned char *out, int out_len)
{
    return PKCS5_PBKDF2_HMAC_SHA1(password, password_len, salt, 16, iterations,
                                  out_len, out);
}

int fresh_key(unsigned char *buffer, int length)
{
    return RAND_bytes(buffer, length);
}

int fresh_private_seed(unsigned char *buffer, int length)
{
    return RAND_priv_bytes(buffer, length);
}
