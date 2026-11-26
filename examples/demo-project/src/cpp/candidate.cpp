// CryptaLoom demo: a C++ type reference, not an executed hash operation.
// The scanner records it as a C1 candidate; do not present it as runtime use.

#include <botan/hash.h>

namespace demo {

void declared_but_not_executed() {
    Botan::SHA_256 digest;
}

}  // namespace demo
