/* Boundary fixture: dead conditional branches, comments and strings. */
#include <nss.h>

void nss_boundary(void) {
#if 0
    HASH_Create(HASH_AlgSHA256);
#endif
    /* PK11_Sign(private_key, &signature, &digest); */
    const char *name = "PK11_Verify";
    (void)name;
}
