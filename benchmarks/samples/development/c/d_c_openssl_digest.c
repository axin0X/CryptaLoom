/* Benchmark sample: OpenSSL digest APIs (synthetic, Apache-2.0). */
#include <openssl/evp.h>
#include <openssl/md5.h>
#include <openssl/sha.h>
#include <stddef.h>

int digest_once(const unsigned char *msg, size_t msg_len,
                unsigned char *out, unsigned int *out_len)
{
    return EVP_Digest(msg, msg_len, out, out_len, EVP_sha256(), NULL);
}

int digest_stream(const unsigned char *part1, size_t len1,
                  const unsigned char *part2, size_t len2,
                  unsigned char *out, unsigned int *out_len)
{
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    if (ctx == NULL) {
        return 0;
    }
    if (EVP_DigestInit_ex(ctx, EVP_sha256(), NULL) != 1) {
        return 0;
    }
    EVP_DigestUpdate(ctx, part1, len1);
    EVP_DigestUpdate(ctx, part2, len2);
    return EVP_DigestFinal_ex(ctx, out, out_len);
}

void legacy_md5(const unsigned char *blob, size_t blob_len, unsigned char *out)
{
    MD5(blob, blob_len, out);
}

void legacy_sha1(const unsigned char *blob, size_t blob_len, unsigned char *out)
{
    SHA_CTX ctx;
    SHA1_Init(&ctx);
    SHA1_Update(&ctx, blob, blob_len);
    SHA1_Final(out, &ctx);
}

/* negative: a local helper with a crypto-sounding name is not an API call */
static int EVP_DigestUpdate_like(int x)
{
    return x + 1;
}

int not_crypto(int x)
{
    return EVP_DigestUpdate_like(x);
}
