/* Nettle public API surface: every symbol declared by the pack is called. */
#include <nettle/aes.h>
#include <nettle/curve25519.h>
#include <nettle/gcm.h>
#include <nettle/hmac.h>
#include <nettle/rsa.h>
#include <nettle/sha2.h>

void nettle_demo(void) {
    struct sha256_ctx sha256;
    sha256_init(&sha256);
    sha256_update(&sha256, 3, (const uint8_t *)"abc");
    sha256_digest(&sha256, 32, digest);

    struct sha512_ctx sha512;
    sha512_init(&sha512);
    sha512_update(&sha512, 3, (const uint8_t *)"abc");
    sha512_digest(&sha512, 64, digest);

    struct aes128_ctx aes128;
    aes128_set_encrypt_key(&aes128, key);
    aes128_set_decrypt_key(&aes128, key);
    aes128_encrypt(&aes128, 16, out, in);
    aes128_decrypt(&aes128, 16, out, in);

    struct aes256_ctx aes256;
    aes256_set_encrypt_key(&aes256, key);
    aes256_set_decrypt_key(&aes256, key);
    aes256_encrypt(&aes256, 16, out, in);
    aes256_decrypt(&aes256, 16, out, in);

    struct hmac_sha256_ctx hmac;
    hmac_sha256_set_key(&hmac, 32, key);
    hmac_sha256_update(&hmac, 3, (const uint8_t *)"abc");
    hmac_sha256_digest(&hmac, 32, digest);

    curve25519_mul(shared, scalar, point);
    curve25519_mul_g(public_key, scalar);

    struct gcm_aes128_ctx gcm128;
    gcm_aes128_encrypt(&gcm128, 16, out, in);
    gcm_aes128_decrypt(&gcm128, 16, out, in);

    struct gcm_aes256_ctx gcm256;
    gcm_aes256_encrypt(&gcm256, 16, out, in);
    gcm_aes256_decrypt(&gcm256, 16, out, in);

    struct rsa_public_key public_key;
    struct rsa_private_key private_key;
    rsa_public_key_init(&public_key);
    rsa_public_key_prepare(&public_key);
    rsa_private_key_init(&private_key);
    rsa_private_key_prepare(&private_key);
}
