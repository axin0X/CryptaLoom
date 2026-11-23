/* Boundary fixtures for the OpenSSL signature rules.
 *
 * Preprocessor behaviour after the v1.2 quality hardening:
 *
 * 1. SIGN_IT is a function-like single-call macro: it expands to
 *    EVP_DigestSignInit and is reported with a provenance note;
 * 2. an indirect call through a pointer never assigned from a known symbol
 *    has no provable target, so it is a miss;
 * 3. a call inside a constant-disabled #if 0 branch is dropped, because it is
 *    not compiled into the program.
 *
 * Points 2 and 3 are asserted as silence by the suite.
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
