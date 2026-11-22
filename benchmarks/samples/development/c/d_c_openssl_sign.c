/* Benchmark sample: OpenSSL sign / verify / RSA encrypt (synthetic, Apache-2.0). */
#include <openssl/evp.h>
#include <openssl/rsa.h>
#include <openssl/x509.h>
#include <stddef.h>

int sign_message(EVP_PKEY *pkey, const unsigned char *msg, size_t msg_len,
                 unsigned char *sig, size_t *sig_len)
{
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    if (EVP_DigestSignInit(ctx, NULL, EVP_sha256(), NULL, pkey) != 1) {
        return 0;
    }
    return EVP_DigestSign(ctx, sig, sig_len, msg, msg_len);
}

int verify_message(EVP_PKEY *pkey, const unsigned char *msg, size_t msg_len,
                   const unsigned char *sig, size_t sig_len)
{
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    if (EVP_DigestVerifyInit(ctx, NULL, EVP_sha256(), NULL, pkey) != 1) {
        return 0;
    }
    return EVP_DigestVerify(ctx, sig, sig_len, msg, msg_len);
}

int wrap_key(RSA *rsa, const unsigned char *key, size_t key_len,
             unsigned char *out)
{
    return RSA_public_encrypt((int)key_len, key, out, rsa, RSA_PKCS1_OAEP_PADDING);
}

int unwrap_key(RSA *rsa, const unsigned char *wrapped, size_t wrapped_len,
               unsigned char *out)
{
    return RSA_private_decrypt((int)wrapped_len, wrapped, out, rsa,
                               RSA_PKCS1_OAEP_PADDING);
}

int make_rsa_key(RSA **rsa, BIGNUM *exponent)
{
    *rsa = RSA_new();
    return RSA_generate_key_ex(*rsa, 3072, exponent, NULL);
}

int check_cert(X509 *cert, EVP_PKEY *issuer_key)
{
    return X509_verify(cert, issuer_key);
}
