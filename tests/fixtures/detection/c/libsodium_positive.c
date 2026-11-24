#include <sodium.h>

void libsodium_fixture(const unsigned char *key, const unsigned char *nonce,
                       const unsigned char *message, unsigned char *cipher,
                       unsigned char *plain, unsigned char *sig,
                       unsigned char *pk, unsigned char *sk)
{
    sodium_init();

    crypto_aead_chacha20poly1305_encrypt(cipher, &clen, message, mlen,
                                         aad, aad_len, NULL, nonce, key);
    crypto_aead_chacha20poly1305_encrypt_detached(cipher, tag, &tag_len,
                                                  message, mlen, aad, aad_len,
                                                  NULL, nonce, key);
    crypto_aead_chacha20poly1305_decrypt(plain, &mlen, NULL, cipher, clen,
                                         aad, aad_len, nonce, key);
    crypto_aead_chacha20poly1305_decrypt_detached(plain, NULL, cipher, clen,
                                                  tag, tag_len, aad, aad_len,
                                                  nonce, key);

    crypto_aead_xchacha20poly1305_ietf_encrypt(cipher, &clen, message, mlen,
                                               aad, aad_len, NULL, nonce, key);
    crypto_aead_xchacha20poly1305_ietf_encrypt_detached(cipher, tag, &tag_len,
                                                        message, mlen, aad,
                                                        aad_len, NULL, nonce,
                                                        key);
    crypto_aead_xchacha20poly1305_ietf_decrypt(plain, &mlen, NULL, cipher,
                                               clen, aad, aad_len, nonce, key);
    crypto_aead_xchacha20poly1305_ietf_decrypt_detached(plain, NULL, cipher,
                                                        clen, tag, tag_len,
                                                        aad, aad_len, nonce,
                                                        key);

    crypto_sign_ed25519_keypair(pk, sk);
    crypto_sign_ed25519_seed_keypair(pk, sk, seed);
    crypto_sign_ed25519(sig, &sig_len, message, mlen, sk);
    crypto_sign_ed25519_detached(sig, &sig_len, message, mlen, sk);
    crypto_sign_ed25519_open(plain, &mlen, sig, sig_len, pk);
    crypto_sign_ed25519_verify_detached(sig, message, mlen, pk);

    crypto_pwhash(out, out_len, password, password_len, salt, opslimit,
                  memlimit, crypto_pwhash_ALG_ARGON2ID13);
    crypto_pwhash(out, out_len, password, password_len, salt, opslimit,
                  memlimit, crypto_pwhash_alg_argon2i13());
    crypto_pwhash_str(str, password, password_len, opslimit, memlimit);
    crypto_pwhash_str_verify(str, password, password_len);

    crypto_pwhash_argon2id(out, out_len, password, password_len, salt, opslimit,
                           memlimit, crypto_pwhash_ALG_ARGON2ID13);
    crypto_pwhash_argon2id_str(str, password, password_len, opslimit, memlimit);
    crypto_pwhash_argon2id_str_verify(str, password, password_len);
    crypto_pwhash_argon2i(out, out_len, password, password_len, salt, opslimit,
                          memlimit, crypto_pwhash_ALG_ARGON2I13);
    crypto_pwhash_argon2i_str(str, password, password_len, opslimit, memlimit);
    crypto_pwhash_argon2i_str_verify(str, password, password_len);

    crypto_box_seal(cipher, message, mlen, pk);
}
