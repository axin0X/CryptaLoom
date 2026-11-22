#define HASH mbedtls_sha256_ret

void mbedtls_boundary(const unsigned char *data, unsigned char *out)
{
#if 0
    mbedtls_sha256_ret(data, 4, out, 0);
    mbedtls_gcm_encrypt(&gcm, 0, data, 4, NULL, 0, data, out, out, 16);
#endif
    HASH(data, 4, out, 0);
}
