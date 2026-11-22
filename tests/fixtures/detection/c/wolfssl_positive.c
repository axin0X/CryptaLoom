#include <wolfssl/options.h>
#include <wolfssl/ssl.h>
#include <wolfssl/wolfcrypt/aes.h>
#include <wolfssl/wolfcrypt/ed25519.h>
#include <wolfssl/wolfcrypt/sha256.h>
#include <wolfssl/wolfcrypt/random.h>

void wolfssl_fixture(WOLFSSL_CTX *ctx, WOLFSSL *ssl, Aes *aes,
                     ed25519_key *ed, wc_Sha256 *sha,
                     const unsigned char *message, unsigned char *out)
{
    wolfSSL_Init();
    ctx = wolfSSL_CTX_new(wolfTLSv1_2_client_method());
    ssl = wolfSSL_new(ctx);
    wolfSSL_CTX_set_min_proto_version(ctx, TLS1_2_VERSION);
    wolfSSL_CTX_set_cipher_list(ctx, "ECDHE-RSA-AES128-GCM-SHA256");
    wolfSSL_connect(ssl);
    wolfSSL_accept(ssl);
    wolfSSL_write(ssl, message, 16);
    wolfSSL_read(ssl, out, 16);

    wc_InitSha256(sha);
    wc_Sha256Update(sha, message, 16);
    wc_Sha256Final(sha, out);

    wc_AesGcmEncrypt(aes, out, message, 16, iv, 12, tag, 16, aad, 0);
    wc_AesGcmEncryptInit(aes, key, 16, iv, 12);
    wc_AesGcmEncryptUpdate(aes, out, message, 16, aad, 0);
    wc_AesGcmEncryptFinal(aes, tag, 16);
    wc_AesGcmDecrypt(aes, out, message, 16, iv, 12, tag, 16, aad, 0);
    wc_AesGcmDecryptInit(aes, key, 16, iv, 12);
    wc_AesGcmDecryptUpdate(aes, out, message, 16, aad, 0);
    wc_AesGcmDecryptFinal(aes, tag, 16);

    wc_ed25519_init(ed);
    wc_ed25519_sign_msg(message, 16, out, &out_len, ed);
    wc_ed25519_sign_msg_ex(message, 16, out, &out_len, ed, WC_ED25519_SIG_TYPE);
    wc_ed25519_verify_msg(out, 64, message, 16, &res, ed);
    wc_ed25519_verify_msg_ex(out, 64, message, 16, &res, ed,
                             WC_ED25519_SIG_TYPE);
    wc_ed25519_verify_msg_init(out, 64, ed, WC_ED25519_SIG_TYPE, NULL);
    wc_ed25519_verify_msg_update(message, 16, ed);
    wc_ed25519_verify_msg_final(out, 64, &res, ed);

    WC_RNG rng;
    wc_InitRng(&rng);
    wc_RNG_GenerateBlock(&rng, out, 16);
    wc_RNG_GenerateByte(&rng, out);
}
