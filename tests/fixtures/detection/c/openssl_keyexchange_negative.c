/* Negative fixtures for the OpenSSL key agreement and public-key encryption
 * rules. */
#include <openssl/evp.h>

/* EVP_PKEY_derive(ctx, secret, len) in a comment is not a call. */
static const char *note = "ECDH_compute_key writes the shared secret";
static const char *names[] = {"EVP_PKEY_derive", "RSA_public_encrypt"};

/* Creating a key-agreement context is not deriving a secret. */
EVP_PKEY_CTX *make_derive_context(void)
{
    return EVP_PKEY_CTX_new_id(EVP_PKEY_EC, NULL);
}

struct crypto_usage {
    int EVP_PKEY_encrypt;
    int RSA_private_decrypt;
};

int unrelated(int EVP_PKEY_decrypt, int ECDH_compute_key)
{
    return EVP_PKEY_decrypt + ECDH_compute_key;
}
