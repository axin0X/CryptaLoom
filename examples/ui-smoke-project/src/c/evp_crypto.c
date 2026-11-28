/* UI smoke fixture: OpenSSL EVP usage in C.
 *
 * Static fixture only; no key material and nothing here is executed.
 * AES-256-CBC is legacy (no authentication); MD5 is weak.
 */

#include <openssl/evp.h>
#include <openssl/md5.h>

EVP_CIPHER_CTX *make_cbc_context(void) {
    EVP_CIPHER_CTX *ctx = EVP_CIPHER_CTX_new();
    EVP_EncryptInit_ex(ctx, EVP_aes_256_cbc(), NULL, NULL, NULL);
    return ctx;
}

int encrypt_block(EVP_CIPHER_CTX *ctx, unsigned char *out, const unsigned char *in, int len) {
    int written = 0;
    EVP_EncryptUpdate(ctx, out, &written, in, len);
    return written;
}

int md5_of_buffer(unsigned char out[16], const unsigned char *in, unsigned int len) {
    MD5_CTX ctx;
    MD5_Init(&ctx);
    MD5_Update(&ctx, in, len);
    return MD5_Final(out, &ctx);
}

int sha256_sign(EVP_PKEY_CTX *pkey, const unsigned char *msg, size_t msg_len) {
    EVP_MD_CTX *md = EVP_MD_CTX_new();
    EVP_DigestSignInit(md, &pkey, EVP_sha256(), NULL, NULL);
    return EVP_DigestSign(md, NULL, &msg_len, msg, msg_len);
}
