/* Positive fixtures for modern OpenSSL 3.x APIs.
 *
 * Skeleton code only: nothing is compiled or linked and no key material exists.
 * Shapes follow the OpenSSL 3.0 man pages so the call nodes match real code.
 */
#include <openssl/evp.h>
#include <openssl/ssl.h>

void modern_keygen(EVP_PKEY_CTX *ctx, EVP_PKEY **out)
{
    ctx = EVP_PKEY_CTX_new_id(EVP_PKEY_RSA, NULL);
    EVP_PKEY_keygen_init(ctx);
    EVP_PKEY_keygen(ctx, out);
}

void modern_mac(EVP_MAC *mac, EVP_MAC_CTX *mctx,
                const unsigned char *key, size_t keylen,
                const unsigned char *data, size_t datalen,
                unsigned char *out, size_t outsize)
{
    mac = EVP_MAC_fetch(NULL, "HMAC", NULL);
    mctx = EVP_MAC_CTX_new(mac);
    EVP_MAC_init(mctx, key, keylen, NULL);
    EVP_MAC_update(mctx, data, datalen);
    EVP_MAC_final(mctx, out, NULL, outsize);
}

SSL_CTX *modern_tls_context(void)
{
    SSL_CTX *ctx = SSL_CTX_new(TLS_method());
    SSL_CTX *server = SSL_CTX_new(TLS_server_method());
    SSL_CTX *client = SSL_CTX_new(TLS_client_method());
    (void)server;
    return ctx ? ctx : client;
}
