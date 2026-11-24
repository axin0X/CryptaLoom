/* BearSSL public API surface: every symbol declared by the pack is called. */
#include <bearssl.h>

void bearssl_demo(void) {
    br_sha256_context sha256;
    br_sha256_init(&sha256);
    br_sha256_update(&sha256, "abc", 3);
    br_sha256_out(&sha256, digest);

    br_aes_ct_cbcenc_keys enc;
    br_aes_ct_cbcdec_keys dec;
    br_aes_ct_cbcenc_init(&enc, key, sizeof key);
    br_aes_ct_cbcenc_run(&enc, iv, data, sizeof data);
    br_aes_ct_cbcdec_init(&dec, key, sizeof key);
    br_aes_ct_cbcdec_run(&dec, iv, data, sizeof data);

    br_ec_private_key ec_private;
    br_ec_public_key ec_public;
    br_ecdsa_sign(br_ec_get_default(), &ec_private, hash, signature);
    br_ecdsa_vrfy(br_ec_get_default(), &ec_public, hash, signature);

    br_rsa_public_key rsa_public;
    br_rsa_private_key rsa_private;
    br_rsa_public(rsa_public, input, output);
    br_rsa_private(rsa_private, input, output);

    br_ssl_client_context client;
    br_ssl_client_init_full(&client, &x509, &x509);
    br_ssl_client_reset(&client, "example.com", 0);
    br_ssl_engine_set_buffer(&client.eng, buffer, sizeof buffer, 1);
}
