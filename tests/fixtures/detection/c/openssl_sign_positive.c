/* Positive fixtures for the OpenSSL signature rules.
 *
 * Skeleton code only: nothing here is compiled or linked, and no key material
 * is present. The shapes mirror the OpenSSL 3.0 man pages so the call nodes the
 * detector sees are the same ones real code produces.
 */
#include <openssl/evp.h>
#include <openssl/rsa.h>

int sign_with_evp(EVP_MD_CTX *md_ctx, EVP_PKEY_CTX *pkey_ctx,
                  const unsigned char *msg, size_t msg_len,
                  unsigned char *sig, size_t *sig_len)
{
    EVP_DigestSignInit(md_ctx, NULL, EVP_sha256(), NULL, pkey_ctx);
    EVP_DigestSign(md_ctx, sig, sig_len, msg, msg_len);
    return EVP_DigestSignFinal(md_ctx, sig, sig_len);
}

int verify_with_evp(EVP_MD_CTX *md_ctx, const unsigned char *msg, size_t msg_len,
                    const unsigned char *sig, size_t sig_len)
{
    EVP_DigestVerifyInit(md_ctx, NULL, EVP_sha256(), NULL, NULL);
    EVP_DigestVerify(md_ctx, sig, sig_len, msg, msg_len);
    return EVP_DigestVerifyFinal(md_ctx, sig, sig_len);
}

RSA *generate_rsa_key(void)
{
    RSA *key = RSA_new();
    BIGNUM *exponent = BN_new();
    RSA_generate_key_ex(key, 3072, exponent, NULL);
    return key;
}

/* The deprecated one-shot form is still present in long-lived code bases. */
RSA *generate_rsa_key_legacy(void)
{
    return RSA_generate_key(2048, RSA_F4, NULL, NULL);
}
