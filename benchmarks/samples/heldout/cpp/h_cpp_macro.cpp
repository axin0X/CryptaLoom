// Benchmark held-out sample: macro alias + inline wrapper (synthetic, Apache-2.0).
extern "C" {
#include <openssl/evp.h>
#include <openssl/rand.h>
}

#include <cstddef>

#define DIGEST256(m, l, o, ol) EVP_Digest((m), (l), (o), (ol), EVP_sha256(), NULL)

static inline int fill_random(unsigned char* out, int out_len)
{
    return RAND_bytes(out, out_len);
}

int wrapper_digest(const unsigned char* msg, size_t msg_len,
                   unsigned char* out, unsigned int* out_len)
{
    /* boundary: the crypto call is hidden behind a macro alias */
    return DIGEST256(msg, msg_len, out, out_len);
}

int wrapper_random(unsigned char* out, int out_len)
{
    return fill_random(out, out_len);
}

// negative: a constexpr helper with a crypto-sounding name
constexpr int RAND_bytes_like(int x)
{
    return x * 2;
}

int not_crypto(int x)
{
    return RAND_bytes_like(x);
}
