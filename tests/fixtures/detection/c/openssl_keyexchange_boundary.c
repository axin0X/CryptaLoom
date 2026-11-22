/* Boundary fixtures for the OpenSSL key agreement rules.
 *
 * A wrapper function that internally calls EVP_PKEY_derive is reported once, at
 * the call site. The wrapper's own callers are not reported: no call graph
 * exists in v0.2.
 */
#include <openssl/evp.h>

#define DERIVE(ctx, out, len) EVP_PKEY_derive((ctx), (out), (len))

static int derive_shared(EVP_PKEY_CTX *ctx, unsigned char *out, size_t *len);

int boundary_cases(EVP_PKEY_CTX *ctx, unsigned char *out, size_t *len)
{
    DERIVE(ctx, out, len);
    derive_shared(ctx, out, len);
#if 0
    EVP_PKEY_derive_set_peer(ctx, NULL);
#endif
    return 0;
}
