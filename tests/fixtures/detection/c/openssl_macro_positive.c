/* Positive fixtures for v1.2 C preprocessor/pointer hardening.
 * Function-like single-call macros expand to the wrapped crypto call; a local
 * function pointer assigned from a known symbol is tracked to that symbol.
 * Synthetic, Apache-2.0; never compiled or executed.
 */
#include <openssl/evp.h>
#include <openssl/rand.h>

#define DIGEST_ONCE(m, l, o, ol) EVP_Digest((m), (l), (o), (ol), EVP_sha256(), NULL)
#define FILL_RANDOM(o, l) RAND_bytes((o), (l))

typedef int (*digest_fn)(const unsigned char *, size_t, unsigned char *,
                         unsigned int *, const void *, void *);

int macro_digest(const unsigned char *msg, size_t len, unsigned char *out,
                 unsigned int *out_len)
{
    return DIGEST_ONCE(msg, len, out, out_len);
}

int macro_random(unsigned char *out, int len)
{
    return FILL_RANDOM(out, len);
}

int pointer_digest(const unsigned char *msg, size_t len, unsigned char *out,
                   unsigned int *out_len)
{
    digest_fn fn = EVP_Digest;
    return fn(msg, len, out, out_len, EVP_sha256(), NULL);
}