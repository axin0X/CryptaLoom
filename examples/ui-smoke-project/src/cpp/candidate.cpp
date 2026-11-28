// UI smoke fixture: a C++ type reference, not an executed hash operation.
// The scanner records it as a candidate; it must not be presented as runtime use.

#include <botan/hash.h>

namespace smoke {

void declared_but_not_executed() {
    Botan::SHA_256 digest;
}

}  // namespace smoke
