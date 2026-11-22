/* Negative fixtures for the OpenSSL digest, MAC and legacy hash rules. */
#include <openssl/evp.h>
#include <openssl/hmac.h>

/* HMAC_Init_ex(ctx, key, len, md, engine) in a comment is not a call. */
static const char *note = "HMAC_Final writes the tag into out";
static const char *hashes[] = {"MD5_Init", "SHA1_Update", "EVP_DigestFinal_ex"};

/* Fetching an algorithm object is not hashing. */
const EVP_MD *hash_algorithm(void)
{
    return EVP_sha256();
}

/* A context type named after the API is still a type. */
typedef struct {
    int MD5_Final;
    int X509_verify;
} audit_record;

int unrelated(int EVP_DigestUpdate, int HMAC_Update)
{
    return EVP_DigestUpdate + HMAC_Update;
}
