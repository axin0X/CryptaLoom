/* Boundary fixtures for the OpenSSL symmetric cipher rules.
 *
 * 1. an aliased macro is a miss;
 * 2. a call through a typed function pointer is a miss;
 * 3. a call in a dead #if 0 branch is dropped (constant condition only).
 */
#include <openssl/evp.h>

#define ENCRYPT_INIT(ctx, cipher) EVP_EncryptInit_ex((ctx), (cipher), NULL, NULL, NULL)

typedef int (*init_fn)(EVP_CIPHER_CTX *, const EVP_CIPHER *, ENGINE *,
                       const unsigned char *, const unsigned char *);

int boundary_cases(EVP_CIPHER_CTX *ctx, init_fn fn, const EVP_CIPHER *cipher)
{
    ENCRYPT_INIT(ctx, cipher);
    fn(ctx, cipher, NULL, NULL, NULL);
#if 0
    EVP_DecryptInit_ex(ctx, cipher, NULL, NULL, NULL);
#endif
    return 0;
}
