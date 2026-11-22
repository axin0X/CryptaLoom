/* Boundary fixtures for the OpenSSL digest and MAC rules. */
#include <openssl/evp.h>

#define DIGEST_INIT(ctx) EVP_DigestInit_ex((ctx), EVP_sha256(), NULL)

static int (*start_digest)(EVP_MD_CTX *, const EVP_MD *, ENGINE *);

int boundary_cases(EVP_MD_CTX *ctx)
{
    DIGEST_INIT(ctx);
    start_digest(ctx, EVP_sha256(), NULL);
#if 0
    EVP_DigestUpdate(ctx, NULL, 0);
#endif
    return 0;
}
