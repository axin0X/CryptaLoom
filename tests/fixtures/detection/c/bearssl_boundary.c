/* Boundary fixture: dead conditional branches, comments and strings. */
#include <bearssl.h>

void bearssl_boundary(void) {
#if 0
    br_sha256_init(&dead_sha256);
#endif
    /* br_ecdsa_sign(&comment_key, ...); */
    const char *name = "br_ssl_client_init_full";
    (void)name;
}
