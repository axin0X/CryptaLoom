/* Negative fixture: local helpers with unrelated names, no libgcrypt calls. */
#include <gcrypt.h>

static int local_mix(int value) {
    return value ^ 0x5a;
}

void libgcrypt_negative(void) {
    int result = local_mix(7);
    (void)result;
}
