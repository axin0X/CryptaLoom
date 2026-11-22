/* Positive fixtures for SM2 key establishment.
 * Symbols are taken verbatim from GmSSL 3.x include/gmssl/sm2.h.
 */
#include <gmssl/sm2.h>

int sm2_ecdh_low_level(const SM2_KEY *key, const SM2_KEY *peer, uint8_t out[32])
{
    return sm2_do_ecdh(key, peer, out);
}

int sm2_ecdh_point(const SM2_KEY *key, const uint8_t point[65], uint8_t out[32])
{
    return sm2_ecdh(key, point, out);
}

int sm2_key_agreement(int initiator, const SM2_KEY *key, const char *id,
                      const SM2_KEY *peer_key, const char *peer_id,
                      const SM2_KEY *exchange_key, const uint8_t peer_exchange[65],
                      uint8_t out[32])
{
    return sm2_key_exchange(initiator, key, id, 0, peer_key, peer_id, 0,
                            exchange_key, peer_exchange, 0, 32, out);
}

int sm2_key_agreement_confirm(int initiator, const SM2_KEY *key, const char *id,
                              const SM2_KEY *peer_key, const char *peer_id,
                              const SM2_KEY *exchange_key, const uint8_t peer_exchange[65],
                              const uint8_t point[65], uint8_t confirm[32])
{
    return sm2_key_exchange_compute_confirm(initiator, key, id, 0, peer_key, peer_id, 0,
                                            exchange_key, peer_exchange, point, confirm);
}

int sm2_key_agreement_check(int initiator, const SM2_KEY *key, const char *id,
                            const SM2_KEY *peer_key, const char *peer_id,
                            const SM2_KEY *exchange_key, const uint8_t peer_exchange[65],
                            const uint8_t point[65], const uint8_t confirm[32])
{
    return sm2_key_exchange_verify_confirm(initiator, key, id, 0, peer_key, peer_id, 0,
                                           exchange_key, peer_exchange, point, confirm);
}
