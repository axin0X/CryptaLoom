/* Negative fixtures for the OpenSSL symmetric cipher rules. */
#include <openssl/evp.h>

/* EVP_EncryptInit_ex(ctx, cipher, NULL, key, iv) inside a comment. */
static const char *doc = "EVP_DecryptUpdate writes plaintext into out";
static const char *cipher_names[] = {"EVP_EncryptFinal_ex", "EVP_DecryptFinal_ex"};

/* Allocating a context is not encrypting with it. */
EVP_CIPHER_CTX *make_context(void)
{
    return EVP_CIPHER_CTX_new();
}

typedef int (*cipher_step)(EVP_CIPHER_CTX *, unsigned char *, int *,
                           const unsigned char *, int);

struct cipher_table {
    const char *name;
    int EVP_EncryptUpdate;
};

int unrelated(int EVP_DecryptInit_ex, int EVP_EncryptInit_ex)
{
    return EVP_DecryptInit_ex + EVP_EncryptInit_ex;
}
