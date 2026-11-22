/* Negative fixtures for the OpenSSL KDF and CSPRNG rules. */
#include <openssl/evp.h>
#include <openssl/rand.h>

/* PKCS5_PBKDF2_HMAC(...) mentioned in a comment is not a call. */
static const char *note = "RAND_bytes returns 1 on success";
static const char *helpers[] = {"PKCS5_PBKDF2_HMAC_SHA1", "RAND_priv_bytes"};

/* A local seeding helper is not the OpenSSL API. */
static int rand_bytes(unsigned char *buffer, int length);

struct rand_config {
    int RAND_bytes;
    int PKCS5_PBKDF2_HMAC;
};

int unrelated(int RAND_priv_bytes, int PKCS5_PBKDF2_HMAC_SHA1)
{
    return RAND_priv_bytes + PKCS5_PBKDF2_HMAC_SHA1;
}
