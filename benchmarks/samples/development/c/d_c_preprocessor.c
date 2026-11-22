/* Benchmark sample: preprocessor / macro / indirect-call boundaries.
 * Synthetic, Apache-2.0. The relaxed-parse path must keep every recovered
 * call at candidate confidence; macro aliases and function pointers are
 * honest blind spots unless the tool can prove the expansion.
 */
#include <openssl/evp.h>
#include <openssl/md5.h>
#include <stddef.h>

#define HASH_ONCE(m, l, o, ol) EVP_Digest((m), (l), (o), (ol), EVP_sha256(), NULL)

int conditional_digest(const unsigned char *msg, size_t msg_len,
                       unsigned char *out, unsigned int *out_len)
{
#ifdef USE_FAST_PATH
    return EVP_Digest(msg, msg_len, out, out_len, EVP_sha256(), NULL);
#else
    MD5(msg, msg_len, out);
    *out_len = 16;
    return 1;
#endif
}

int macro_digest(const unsigned char *msg, size_t msg_len,
                 unsigned char *out, unsigned int *out_len)
{
    /* boundary: crypto call hidden behind a macro alias */
    return HASH_ONCE(msg, msg_len, out, out_len);
}

typedef int (*digest_fn)(const unsigned char *, size_t, unsigned char *,
                         unsigned int *, const EVP_MD *, ENGINE *);

int indirect_digest(const unsigned char *msg, size_t msg_len,
                    unsigned char *out, unsigned int *out_len)
{
    digest_fn fn = EVP_Digest; /* reference, not a call */
    /* boundary: indirect call through a function pointer */
    return fn(msg, msg_len, out, out_len, EVP_sha256(), NULL);
}
