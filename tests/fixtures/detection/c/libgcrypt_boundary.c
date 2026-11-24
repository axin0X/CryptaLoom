/* Boundary fixture: dead conditional branches, comments and strings. */
#include <gcrypt.h>

void libgcrypt_boundary(void) {
#if 0
    gcry_md_open(&dead_md, GCRY_MD_SHA256, 0);
#endif
    /* gcry_cipher_open(&comment_cipher, ...); */
    const char *name = "gcry_pk_sign";
    (void)name;
}
