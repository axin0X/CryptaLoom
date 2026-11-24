// Botan 3.x public API surface: type declarations and factory calls.
// Every rule symbol must appear here at least once.
#include <botan/botan.h>

using namespace Botan;

void botan_demo() {
    AutoSeeded_RNG rng;
    TLS::Client* client = nullptr;
    TLS::Server* server = nullptr;
    PK_Signer* signer = nullptr;
    PK_Verifier* verifier = nullptr;

    auto hash = HashFunction::create_or_throw("SHA-256");
    auto hash_optional = HashFunction::create("SHA-512");
    auto cipher = Cipher_Mode::create_or_throw("AES-128/CBC/PKCS7", Cipher_Dir::Encryption);
    auto cipher_optional = Cipher_Mode::create("AES-256/GCM", Cipher_Dir::Decryption);
    auto mac = MessageAuthenticationCode::create_or_throw("HMAC(SHA-256)");
    auto mac_optional = MessageAuthenticationCode::create("HMAC(SHA-512)");

    SHA_256 sha256;
    AES_128 aes128;
    AES_256 aes256;
    SM4 sm4;
}

void botan_method_demo(PK_Signer* signer, PK_Verifier* verifier, AutoSeeded_RNG* rng,
                       unsigned char* data, unsigned int len) {
    signer->sign_message(data, len);
    verifier->verify_message(data, len);
    rng->randomize(data, len);
}
