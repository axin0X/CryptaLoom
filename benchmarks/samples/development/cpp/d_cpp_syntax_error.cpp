// Benchmark sample: broken C++ syntax (synthetic, Apache-2.0).
// The missing closing brace makes the normal parse fail; any recovered call
// must stay a degraded C0 candidate, never a confirmed finding.
extern "C" {
#include <openssl/evp.h>
}

#include <cstddef>

int broken_digest(const unsigned char* msg, size_t msg_len,
                  unsigned char* out, unsigned int* out_len)
{
    if (EVP_Digest(msg, msg_len, out, out_len, EVP_sha256(), nullptr) != 1) {
        return 0;
    }
    return 1;
// missing closing brace below is intentional
