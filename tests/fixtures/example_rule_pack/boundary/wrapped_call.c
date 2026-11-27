/*
 * SCHEMA FIXTURE ONLY - not analysed by any CryptaLoom code path.
 *
 * Boundary case: the symbol is reached through a local wrapper. Scans must
 * treat this as a candidate at most (no intra-procedural tracking yet);
 * limited wrapper/call-chain evidence may raise confidence but is not required.
 */
#include "example_crypto.h"

static int local_wrapper(example_ctx *ctx)
{
    return Example_SignInit(ctx, EXAMPLE_ALG_UNKNOWN, 0, 0);
}

int sign_via_wrapper(example_ctx *ctx)
{
    return local_wrapper(ctx);
}
