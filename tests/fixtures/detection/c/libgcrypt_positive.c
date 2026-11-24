/* libgcrypt public API surface: every symbol declared by the pack is called. */
#include <gcrypt.h>

void libgcrypt_demo(void) {
    gcry_md_hd_t md;
    gcry_md_open(&md, GCRY_MD_SHA256, 0);
    gcry_md_write(md, "abc", 3);
    gcry_md_read(md, GCRY_MD_SHA256);
    gcry_md_close(md);

    gcry_cipher_hd_t cipher;
    gcry_cipher_open(&cipher, GCRY_CIPHER_AES128, GCRY_CIPHER_MODE_CBC, 0);
    gcry_cipher_setkey(cipher, key, 16);
    gcry_cipher_encrypt(cipher, out, 16, in, 16);
    gcry_cipher_decrypt(cipher, out, 16, in, 16);

    gcry_sexp_t signature;
    gcry_pk_sign(&signature, data, private_key);
    gcry_pk_sign_md(&signature, digest, private_key);
    gcry_pk_verify(signature, data, public_key);
    gcry_pk_verify_md(signature, digest, public_key);

    gcry_kdf_derive(password, password_len, GCRY_KDF_PBKDF2, GCRY_MD_SHA256,
                    salt, salt_len, iterations, keylen, derived);

    gcry_randomize(buffer, sizeof buffer, GCRY_STRONG_RANDOM);
    gcry_create_nonce(nonce, sizeof nonce);
}
