// Benchmark sample: C++ template wrapper around wolfSSL (synthetic, Apache-2.0).
extern "C" {
#include <wolfssl/wolfcrypt/sha256.h>
#include <wolfssl/wolfcrypt/aes.h>
}

#include <cstddef>
#include <cstdint>

template <typename Buffer>
int hash_buffer(const Buffer& buffer, unsigned char* out)
{
    wc_Sha256 sha;
    if (wc_InitSha256(&sha) != 0) {
        return 0;
    }
    if (wc_Sha256Update(&sha, buffer.data(), buffer.size()) != 0) {
        return 0;
    }
    return wc_Sha256Final(&sha, out);
}

int seal_block(Aes* aes, const unsigned char* in, size_t in_len,
               unsigned char* out, const unsigned char* iv, size_t iv_len,
               unsigned char* tag, size_t tag_len)
{
    return wc_AesGcmEncrypt(aes, out, in, static_cast<word32>(in_len),
                            iv, static_cast<word32>(iv_len),
                            tag, static_cast<word32>(tag_len), nullptr, 0);
}

// negative: a template named like a crypto primitive is not an API call
template <typename T>
T Sha256Update(T value)
{
    return value;
}

int not_crypto(int x)
{
    return Sha256Update(x);
}
