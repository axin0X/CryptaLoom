/* Boundary fixtures for the GmSSL rules.
 *
 * 1. GmSSL is commonly wrapped in project macros; a macro alias is a miss
 *    because v0.3 does not expand the preprocessor;
 * 2. a local helper with a similar name is a miss;
 * 3. a call inside a dead #if 0 branch is not compiled and is dropped.
 */
#include <gmssl/sm2.h>

#define SIGN(key, dgst, sig, len) sm2_sign((key), (dgst), (sig), (len))

static int sm2_sign_local(const SM2_KEY *key, const uint8_t dgst[32],
                          uint8_t *sig, size_t *siglen);

int boundary_cases(const SM2_KEY *key, const uint8_t dgst[32], uint8_t *sig, size_t *len)
{
    SIGN(key, dgst, sig, len);
    sm2_sign_local(key, dgst, sig, len);
#if 0
    sm2_verify(key, dgst, sig, *len);
#endif
    return 0;
}
