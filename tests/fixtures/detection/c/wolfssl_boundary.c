#define HANDSHAKE wolfSSL_connect

void wolfssl_boundary(WOLFSSL *ssl)
{
#if 0
    wolfSSL_connect(ssl);
    wc_AesGcmEncrypt(&aes, out, in, 16, iv, 12, tag, 16, NULL, 0);
#endif
    HANDSHAKE(ssl);
}
