/* Negative fixture: local helpers with unrelated names, no NSS calls. */
#include <nss.h>

static int local_hash(int value) {
    return value + 1;
}

void nss_negative(void) {
    int result = local_hash(7);
    (void)result;
}
