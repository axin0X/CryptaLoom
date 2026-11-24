// Crypto++ 8.x public API surface: algorithm types used after
// `using namespace CryptoPP;`, plus explicitly qualified key types.
#include <cryptopp/aes.h>
#include <cryptopp/des.h>
#include <cryptopp/ecdsa.h>
#include <cryptopp/md5.h>
#include <cryptopp/osrng.h>
#include <cryptopp/pwdbased.h>
#include <cryptopp/rsa.h>
#include <cryptopp/sha.h>
#include <cryptopp/sm4.h>

using namespace CryptoPP;

void cryptopp_demo() {
    SHA256 sha256;
    SHA1 sha1;
    SHA512 sha512;
    MD5 md5;
    AES aes;
    DES des;
    TripleDES triple_des;
    SM4 sm4;
    AutoSeededRandomPool rng;
    RSA::PrivateKey private_key;
    RSA::PublicKey public_key;
    ECDSA<ECP, SHA256>::Signer signer;
    PKCS5_PBKDF2_HMAC<SHA256> pbkdf;
}
