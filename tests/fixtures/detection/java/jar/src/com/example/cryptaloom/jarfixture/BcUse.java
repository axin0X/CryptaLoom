package com.example.cryptaloom.jarfixture;

import org.bouncycastle.crypto.signers.SM2Signer;

/** Exercises BC owner-package attribution without a BC Maven dependency. */
public final class BcUse {
    private BcUse() {}

    public static byte[] sign(byte[] message) {
        return new SM2Signer().generateSignature(message);
    }
}
