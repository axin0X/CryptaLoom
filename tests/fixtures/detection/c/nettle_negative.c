/* Negative fixture: local helpers with unrelated names, no Nettle calls. */
#include <nettle/sha2.h>

static int local_digest(const unsigned char *data, unsigned int length) {
    return (int)(data[0] + length);
}

void nettle_negative(void) {
    unsigned char data[4] = {0};
    int result = local_digest(data, sizeof data);
    (void)result;
}
