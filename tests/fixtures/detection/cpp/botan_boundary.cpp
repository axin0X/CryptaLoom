// Boundary fixture: dead branch, local type definition and call syntax
// without a declaration must not produce type_reference hits.
#include <botan/botan.h>

using namespace Botan;

struct AutoSeeded_RNG {
    int marker;
};

void botan_boundary() {
#if 0
    AutoSeeded_RNG dead_rng;
#endif
    auto constructed = AutoSeeded_RNG();
    (void)constructed;
}
