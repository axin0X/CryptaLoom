/* Boundary fixture: dead conditional branches, comments and strings. */
#include <nettle/sha2.h>

void nettle_boundary(void) {
#if 0
    sha256_init(&dead_context);
#endif
    /* sha256_init(&comment_only); */
    const char *name = "sha256_init";
    (void)name;
}
