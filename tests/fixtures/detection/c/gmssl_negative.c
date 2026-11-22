/* Negative fixtures for the GmSSL rules. */
#include <gmssl/sm2.h>

/* sm2_sign(key, dgst, sig, &siglen) in a comment is not a call. */
static const char *note = "sm2_verify returns 1 when the signature is valid";
static const char *symbols[] = {"sm3_init", "sm4_encrypt", "sm4_set_decrypt_key"};

/* A prototype names the symbol without calling it. */
int sm2_sign(const SM2_KEY *key);

struct gmssl_names {
    int sm2_do_sign;
    int sm3_hmac_init;
};

int unrelated(int sm2_encrypt, int sm4_cbc_encrypt_blocks)
{
    return sm2_encrypt + sm4_cbc_encrypt_blocks;
}
