/* Negative fixtures for modern OpenSSL 3.x rules.
 *
 * Nothing here may produce a finding: declarations, macro definitions,
 * comments, strings and a constant-disabled branch are not compilable calls.
 */
#include <openssl/evp.h>
#include <openssl/ssl.h>

/* EVP_PKEY_keygen(ctx, out) in a comment is still a comment. */
static const char *GUIDE = "EVP_MAC_init(ctx, key, keylen, params)";
#define KEYGEN EVP_PKEY_keygen

int EVP_PKEY_keygen(EVP_PKEY_CTX *ctx, EVP_PKEY **out);
int EVP_MAC_init(EVP_MAC_CTX *ctx, const unsigned char *key, size_t keylen,
                 const OSSL_PARAM params[]);
SSL_CTX *SSL_CTX_new(const SSL_METHOD *method);

#if 0
void dead_branch(EVP_PKEY_CTX *ctx, EVP_PKEY **out)
{
    EVP_PKEY_keygen(ctx, out);
}
#endif

int not_a_call(EVP_PKEY_CTX *ctx, EVP_PKEY **out)
{
    int (*keygen)(EVP_PKEY_CTX *, EVP_PKEY **) = EVP_PKEY_keygen;
    (void)keygen;
    return 0;
}
