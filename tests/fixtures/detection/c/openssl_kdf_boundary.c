/* Boundary fixtures for the OpenSSL KDF and CSPRNG rules.
 *
 * A local wrapper that calls RAND_bytes is reported at the call site, but the
 * wrapper itself is not a finding: v0.2 does not follow call graphs.
 */
#include <openssl/rand.h>

#define FILL(buffer, length) RAND_bytes((buffer), (length))

static int rand_bytes(unsigned char *buffer, int length);

int boundary_cases(unsigned char *buffer, int length)
{
    FILL(buffer, length);
    rand_bytes(buffer, length);
#if 0
    RAND_priv_bytes(buffer, length);
#endif
    return 0;
}
