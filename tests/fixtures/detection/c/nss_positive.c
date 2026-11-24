/* NSS public API surface: every symbol declared by the pack is called. */
#include <nss.h>
#include <pk11pub.h>
#include <sechash.h>

void nss_demo(void) {
    HASHContext *hash = HASH_Create(HASH_AlgSHA256);
    HASH_Begin(hash);
    HASH_Update(hash, data, sizeof data);
    HASH_End(hash, digest, &length, sizeof digest);

    SECKEYPrivateKey *private_key = NULL;
    SECKEYPublicKey *public_key = NULL;
    SECItem signature;
    PK11_Sign(private_key, &signature, &digest_item);
    PK11_SignWithMechanism(private_key, CKM_ECDSA, NULL, &signature, &digest_item);
    PK11_Verify(public_key, &signature, &digest_item, NULL);
    PK11_VerifyWithMechanism(public_key, CKM_ECDSA, NULL, &signature, &digest_item);

    PK11SlotInfo *slot = PK11_GetInternalSlot();
    PK11SymKey *sym_key = PK11_CreateContextBySymKey(CKM_AES_CBC, CKA_ENCRYPT, sym_key, NULL);
    PK11_CipherOp(sym_key, out, &out_len, sizeof out, in, sizeof in);
    PK11_DigestOp(hash, data, sizeof data);

    PK11_GenerateKeyPair(slot, CKM_RSA_PKCS_KEY_PAIR_GEN, &param, &public_key, PR_FALSE, PR_FALSE, NULL);
    PK11_GenerateKeyPairWithFlags(slot, CKM_RSA_PKCS_KEY_PAIR_GEN, &param, &public_key, NULL);

    PK11_PubEncrypt(public_key, out, sizeof out, in, sizeof in, NULL);
    PK11_PubDecrypt(private_key, out, &out_len, in, sizeof in, NULL);
}
