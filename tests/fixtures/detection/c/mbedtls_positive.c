#include <mbedtls/ctr_drbg.h>
#include <mbedtls/ecdsa.h>
#include <mbedtls/gcm.h>
#include <mbedtls/sha256.h>
#include <mbedtls/sha512.h>
#include <mbedtls/ssl.h>

void mbedtls_fixture(const unsigned char *data, int len, unsigned char *out)
{
    mbedtls_sha256_starts(&sha256, 0);
    mbedtls_sha256_update(&sha256, data, (unsigned int)len);
    mbedtls_sha256_finish(&sha256, out);
    mbedtls_sha256_ret(data, (unsigned int)len, out, 0);

    mbedtls_sha512_starts(&sha512, 0);
    mbedtls_sha512_update(&sha512, data, (unsigned int)len);
    mbedtls_sha512_finish(&sha512, out);
    mbedtls_sha512_ret(data, (unsigned int)len, out, 0);

    mbedtls_gcm_encrypt(&gcm, 0, data, (unsigned int)len, aad, aad_len,
                        input, output, tag, tag_len);
    mbedtls_gcm_decrypt(&gcm, 0, data, (unsigned int)len, aad, aad_len,
                        input, tag, tag_len, output);

    mbedtls_ecdsa_sign(&grp, &r, &s, &d, md, md_len, f_rng, p_rng);
    mbedtls_ecdsa_sign_det_ext(&grp, &r, &s, &d, md, md_len, MBEDTLS_MD_SHA256,
                               f_rng, p_rng);
    mbedtls_ecdsa_write_signature(&ctx, MBEDTLS_MD_SHA256, md, md_len,
                                  sig, sig_len, f_rng, p_rng);
    mbedtls_ecdsa_write_signature_det(&ctx, md, md_len, sig, sig_len,
                                      MBEDTLS_MD_SHA256);

    mbedtls_ssl_config_defaults(&conf, MBEDTLS_SSL_IS_CLIENT,
                                MBEDTLS_SSL_TRANSPORT_STREAM,
                                MBEDTLS_SSL_PRESET_DEFAULT);
    mbedtls_ssl_conf_min_tls_version(&conf, MBEDTLS_SSL_VERSION_TLS1_2);
    mbedtls_ssl_conf_max_tls_version(&conf, MBEDTLS_SSL_VERSION_TLS1_3);
    mbedtls_ssl_setup(&ssl, &conf);

    mbedtls_ctr_drbg_seed(&drbg, mbedtls_entropy_func, &entropy, NULL, 0);
    mbedtls_ctr_drbg_random(&drbg, out, 32);
}
