/*
 * SCHEMA FIXTURE ONLY - not analysed by any CryptaLoom code path in P0.
 *
 * Demonstrates the "positive" side of an api_detection rule: a direct call to a
 * declared symbol. The library is fictional, so no real detection is implied.
 */
#include "example_crypto.h"

int issue_signature(example_ctx *ctx, const unsigned char *digest, unsigned int digest_len)
{
    return Example_SignInit(ctx, EXAMPLE_ALG_UNKNOWN, digest, digest_len);
}
