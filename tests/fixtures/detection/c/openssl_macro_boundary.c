/* Boundary fixtures for v1.2 C preprocessor/pointer hardening.
 * Reassigned pointers stop being provable; a pointer parameter is never
 * tracked; nested macro expansion stays single-level. Synthetic, Apache-2.0.
 */
#include <openssl/evp.h>

#define DIGEST_ONCE(m, l, o, ol) EVP_Digest((m), (l), (o), (ol), EVP_sha256(), NULL)
#define OUTER(m, l, o, ol) DIGEST_ONCE((m), (l), (o), (ol))

typedef int (*digest_fn)(const unsigned char *, size_t, unsigned char *,
                         unsigned int *, const void *, void *);

int reassigned_pointer(const unsigned char *msg, size_t len, unsigned char *out,
                       unsigned int *out_len)
{
    digest_fn fn = EVP_Digest;
    fn(msg, len, out, out_len, EVP_sha256(), NULL);
    fn = 0;
    fn(msg, len, out, out_len, EVP_sha256(), NULL);
    return 0;
}

int parameter_pointer(digest_fn fn, const unsigned char *msg, size_t len,
                      unsigned char *out, unsigned int *out_len)
{
    fn(msg, len, out, out_len, EVP_sha256(), NULL);
    return 0;
}

int nested_macro(const unsigned char *msg, size_t len, unsigned char *out,
                 unsigned int *out_len)
{
    /* OUTER wraps DIGEST_ONCE: only single-level expansion is supported. */
    return OUTER(msg, len, out, out_len);
}