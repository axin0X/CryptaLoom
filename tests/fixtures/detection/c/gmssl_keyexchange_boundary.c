/* Boundary fixture: initiator and shared-key length are dynamic. */
#include <gmssl/sm2.h>

int sm2_key_agreement_dynamic(int initiator, size_t length, const SM2_KEY *key,
                              const SM2_KEY *peer_key, const SM2_KEY *exchange_key,
                              const uint8_t peer_exchange[65], uint8_t out[256])
{
    return sm2_key_exchange(initiator, key, 0, 0, peer_key, 0, 0,
                            exchange_key, peer_exchange, 0, length, out);
}

/* A macro alias is not expanded; this must stay invisible. */
#define SM2_EXCHANGE sm2_do_ecdh
int sm2_key_agreement_alias(const SM2_KEY *key, const SM2_KEY *peer, uint8_t out[32])
{
    return SM2_EXCHANGE(key, peer, out);
}
