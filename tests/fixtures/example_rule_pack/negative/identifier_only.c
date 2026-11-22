/*
 * SCHEMA FIXTURE ONLY - not analysed by any CryptaLoom code path in P0.
 *
 * Demonstrates the "negative" side of an api_detection rule: the symbol name
 * appears in a comment, a string and an identifier, but is never called.
 * A text-only match here must never be reported as a confirmed API call.
 */
#include <stdio.h>

/* Example_SignInit is mentioned here but not invoked. */
static const char *banner = "Example_SignInit";

struct audit_note {
    int Example_SignInit_count;
};

void describe(void)
{
    struct audit_note note = {0};
    (void)note;
    puts(banner);
}
