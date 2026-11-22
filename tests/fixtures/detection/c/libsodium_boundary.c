#define SIGN crypto_sign_ed25519_detached

void libsodium_boundary(const unsigned char *message, unsigned char *sig)
{
#if 0
    crypto_sign_ed25519_detached(sig, &sig_len, message, mlen, sk);
#endif
    SIGN(sig, &sig_len, message, mlen, sk);
}
