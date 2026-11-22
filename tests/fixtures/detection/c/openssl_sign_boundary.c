/* Boundary fixtures for the OpenSSL signature rules.
 *
 * Three limits of the v0.3 preprocessor layer:
 *
 * 1. a macro alias is not expanded, so SIGN_IT(...) is a miss;
 * 2. an indirect call through a function pointer has no symbol name, so it is
 *    a miss;
 * 3. a call inside a constant-disabled #if 0 branch is dropped, because it is
 *    not compiled into the program.
 *
 * Point 3 is asserted as such by the suite.
 */
#include <openssl/evp.h>

#define SIGN_IT(ctx) EVP_DigestSignInit((ctx), NULL, NULL, NULL, NULL)

static int (*signer)(void *, void *, const void *, void *, void *);

int boundary_cases(EVP_MD_CTX *md_ctx)
{
    SIGN_IT(md_ctx);
    signer(md_ctx, NULL, NULL, NULL, NULL);
#if 0
    EVP_DigestSign(md_ctx, NULL, NULL, NULL, 0);
#endif
    return 0;
}
