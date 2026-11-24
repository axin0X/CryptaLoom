// Negative fixture: local classes shadow the imported Crypto++ names.
#include <cryptopp/sha.h>

using namespace CryptoPP;

class SHA256 {
public:
    int marker;
};

class RSA {
public:
    int marker;
};

void local_shadow() {
    SHA256 sha256;
    RSA rsa;
    (void)sha256;
    (void)rsa;
}
