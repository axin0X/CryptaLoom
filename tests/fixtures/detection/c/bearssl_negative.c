/* Negative fixture: local helpers with unrelated names, no BearSSL calls. */
#include <bearssl.h>

static int local_hash(int value) {
    return value * 31;
}

void bearssl_negative(void) {
    int result = local_hash(7);
    (void)result;
}
