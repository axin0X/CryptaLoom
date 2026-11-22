// Benchmark held-out sample: libsodium in C++ (synthetic, Apache-2.0).
extern "C" {
#include <sodium.h>
}

#include <cstddef>
#include <cstdint>
#include <string>

namespace bench {

int seal_anonymous(const std::string& message,
                   const unsigned char* recipient_pk,
                   unsigned char* out, size_t* out_len)
{
    return crypto_box_seal(out,
                           reinterpret_cast<const unsigned char*>(message.data()),
                           message.size(), recipient_pk);
}

int hash_password(const char* password, size_t password_len, char* out)
{
    return crypto_pwhash_str(out, password, password_len,
                             crypto_pwhash_OPSLIMIT_MODERATE,
                             crypto_pwhash_MEMLIMIT_MODERATE);
}

int verify_password(const char* stored, const char* password, size_t password_len)
{
    return crypto_pwhash_str_verify(stored, password, password_len);
}

}  // namespace bench
