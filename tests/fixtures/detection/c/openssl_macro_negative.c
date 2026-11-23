/* Negative fixtures for v1.2 C preprocessor/pointer hardening. Zero findings.
 * Object-like aliases, #undef'd/undefined/recursive/stringifying/pasting
 * macros, non-single-call bodies, literal-bearing bodies, unprovable pointers
 * and disabled branches must all stay silent. Synthetic, Apache-2.0.
 */
#include <openssl/evp.h>

#define ALIAS EVP_Digest
#define TEMP(m, l, o, ol) EVP_Digest((m), (l), (o), (ol), EVP_sha256(), NULL)
#undef TEMP
#define STR(x) #x
#define PASTE(a, b) a##b
#define BAD(m, l, o, ol) (EVP_Digest((m), (l), (o), (ol), EVP_sha256(), NULL) + 1)
#define LIT(m) EVP_Digest((m), 0, 0, 0, EVP_sha256(), "x")
#define REC(m, l, o, ol) REC2((m), (l), (o), (ol))
#define REC2(m, l, o, ol) EVP_Digest((m), (l), (o), (ol), EVP_sha256(), NULL)

int negative_cases(const unsigned char *msg, size_t len, unsigned char *out,
                   unsigned int *out_len)
{
    ALIAS(msg, len, out, out_len, EVP_sha256(), NULL);
    TEMP(msg, len, out, out_len);
    UNDEFINED_MACRO(msg, len, out, out_len);
    BAD(msg, len, out, out_len);
    LIT(msg);
    REC(msg, len, out, out_len);
    int (*fn)(void) = 0;
    fn();
    return 0;
}

#if 0
int dead_branch(void)
{
    return EVP_Digest(0, 0, 0, 0, EVP_sha256(), NULL);
}
#endif