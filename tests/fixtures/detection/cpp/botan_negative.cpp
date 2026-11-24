// Negative fixture: lookalike names owned by a local class, no Botan type.
#include <botan/botan.h>

class HashFunction {
public:
    static HashFunction* create_or_throw(const char*);
};

void local_lookalike() {
    auto object = HashFunction::create_or_throw("SHA-256");
    int AutoSeeded_RNG = 0;
    (void)object;
    (void)AutoSeeded_RNG;
}
