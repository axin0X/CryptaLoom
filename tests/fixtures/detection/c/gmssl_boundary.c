/* Boundary fixtures for the GmSSL rules.
 *
 * 1. SIGN is a function-like single-call macro wrapping sm2_sign: the v1.2
 *    hardening expands it (provable, single level) and reports sm2_sign with
 *    a provenance note;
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
