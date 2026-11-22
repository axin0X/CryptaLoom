/* Boundary fixtures for modern OpenSSL 3.x rules.
 *
 * 1. a macro alias is not expanded, so KEYGEN_IT(...) is a miss;
 * 2. a call through a function pointer has no symbol name, so it is a miss;
 * 3. an unknown condition (#ifdef) stays active: the configuration is unknown,
 *    and dropping real code would be worse than an extra hit;
 * 4. crypto headers are recorded as hints, not as proof of origin.
 */
#include <openssl/evp.h>

#define KEYGEN_IT(ctx, out) EVP_PKEY_keygen((ctx), (out))

static int (*keygen_ptr)(EVP_PKEY_CTX *, EVP_PKEY **);

int boundary_cases(EVP_PKEY_CTX *ctx, EVP_PKEY **out)
{
    KEYGEN_IT(ctx, out);
    keygen_ptr(ctx, out);
#ifdef ENABLE_KEYGEN
    EVP_PKEY_keygen(ctx, out);
#endif
    return 0;
}
