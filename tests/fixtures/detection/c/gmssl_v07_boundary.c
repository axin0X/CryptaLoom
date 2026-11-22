/* Boundary fixtures for v0.7 GmSSL rules.
 *
 * Symbol names appear in comments, strings and member names, but no call
 * expression is present. The detector must not turn text into a confirmed call.
 */
#include <gmssl/sm9.h>
#include <gmssl/zuc.h>

static const char *sm9_note = "sm9_do_sign is called only in the production path";
static const char *zuc_note = "zuc_init and zuc_encrypt share a state object";

struct gmssl_v07_names {
    int sm9_sign_finish;
    int sm9_kem_encrypt;
    int sm4_gcm_encrypt;
    int zuc_mac_finish;
    int x509_cert_get_details;
};

int gmssl_v07_boundary(int sm9_verify_finish, int zuc_generate_keyword)
{
    return sm9_verify_finish + zuc_generate_keyword;
}
