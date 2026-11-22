/* Negative fixtures for the OpenSSL signature rules.
 *
 * Every block names a symbol without calling it. The suite asserts this file
 * produces zero findings.
 */
#include <openssl/evp.h>

/* EVP_DigestSignInit(md_ctx, NULL, md, NULL, pkey) in a comment is a comment. */
static const char *help_text = "call EVP_DigestSignInit before signing";
static const char *symbol_names[] = {
    "EVP_DigestSign",
    "EVP_DigestVerifyFinal",
};

/* A prototype is a declaration, not a call expression. */
int EVP_DigestSignInit(void *ctx, void *pctx, const void *md, void *engine, void *pkey);

struct api_descriptions {
    const char *sign;
    const char *verify;
};

/* Parameters and locals that reuse symbol names are still just names. */
int unrelated(int EVP_DigestSign, int EVP_DigestVerifyInit)
{
    int sign = EVP_DigestSign;
    int verify = EVP_DigestVerifyInit;
    return sign + verify;
}
