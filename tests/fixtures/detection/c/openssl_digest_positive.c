/* Positive fixtures for the OpenSSL digest, MAC, legacy hash and certificate
 * verification rules. */
#include <openssl/evp.h>
#include <openssl/hmac.h>
#include <openssl/md5.h>
#include <openssl/sha.h>
#include <openssl/x509.h>

int digest_message(EVP_MD_CTX *ctx, const unsigned char *msg, size_t len,
                   unsigned char *out, unsigned int *out_len)
{
    EVP_DigestInit_ex(ctx, EVP_sha256(), NULL);
    EVP_DigestUpdate(ctx, msg, len);
    return EVP_DigestFinal_ex(ctx, out, out_len);
}

int digest_once(const unsigned char *msg, size_t len, unsigned char *out)
{
    return EVP_Digest(msg, len, out, NULL, EVP_sha256(), NULL);
}

int mac_message(HMAC_CTX *ctx, const unsigned char *key, int key_len,
                const unsigned char *msg, size_t len, unsigned char *out,
                unsigned int *out_len)
{
    HMAC_Init_ex(ctx, key, key_len, EVP_sha256(), NULL);
    HMAC_Update(ctx, msg, len);
    return HMAC_Final(ctx, out, out_len);
}

int mac_once(const unsigned char *key, int key_len, const unsigned char *msg,
             size_t len, unsigned char *out, unsigned int *out_len)
{
    return HMAC(EVP_sha256(), key, key_len, msg, len, out, out_len);
}

int legacy_md5(const unsigned char *msg, size_t len, unsigned char *out)
{
    MD5_CTX ctx;
    MD5_Init(&ctx);
    MD5_Update(&ctx, msg, len);
    MD5_Final(out, &ctx);
    return MD5(msg, len, out) != NULL;
}

int legacy_sha1(const unsigned char *msg, size_t len, unsigned char *out)
{
    SHA_CTX ctx;
    SHA1_Init(&ctx);
    SHA1_Update(&ctx, msg, len);
    SHA1_Final(out, &ctx);
    return SHA1(msg, len, out) != NULL;
}

int check_certificate_signature(X509 *cert, EVP_PKEY *key)
{
    return X509_verify(cert, key);
}
