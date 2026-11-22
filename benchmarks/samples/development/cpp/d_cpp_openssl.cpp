// Benchmark sample: C++ translation unit using OpenSSL (synthetic, Apache-2.0).
extern "C" {
#include <openssl/evp.h>
#include <openssl/hmac.h>
}

#include <cstddef>
#include <vector>

namespace bench {

class Hasher {
public:
    bool digest(const std::vector<unsigned char>& msg,
                unsigned char* out, unsigned int* out_len)
    {
        return EVP_Digest(msg.data(), msg.size(), out, out_len,
                          EVP_sha256(), nullptr) == 1;
    }

    bool mac(const unsigned char* key, size_t key_len,
             const unsigned char* msg, size_t msg_len,
             unsigned char* out, unsigned int* out_len)
    {
        return HMAC(EVP_sha256(), key, static_cast<int>(key_len),
                    msg, msg_len, out, out_len) != nullptr;
    }
};

}  // namespace bench

int use_hasher(const unsigned char* msg, size_t msg_len,
               unsigned char* out, unsigned int* out_len)
{
    bench::Hasher hasher;
    std::vector<unsigned char> buffer(msg, msg + msg_len);
    return hasher.digest(buffer, out, out_len) ? 1 : 0;
}
