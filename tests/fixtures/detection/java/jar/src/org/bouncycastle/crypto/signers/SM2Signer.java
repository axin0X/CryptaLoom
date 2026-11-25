package org.bouncycastle.crypto.signers;

/**
 * Minimal stand-in for a Bouncy Castle signer, compiled into the fixture JAR.
 * The detector attributes it by the exact owner package, not by a POM entry.
 */
public final class SM2Signer {
    public byte[] generateSignature(byte[] message) {
        return message;
    }
}
