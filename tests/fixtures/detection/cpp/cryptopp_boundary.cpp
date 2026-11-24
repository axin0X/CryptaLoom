// Boundary fixture: a dead branch and a constructor-call expression are
// not type declarations and must not produce TYPE_REFERENCE hits.
#include <cryptopp/sha.h>

using namespace CryptoPP;

void cryptopp_boundary() {
#if 0
    CryptoPP::SHA256 dead_hash;
#endif
    auto constructed = CryptoPP::SHA256();
    (void)constructed;
}
