package com.example.provider;

import java.security.MessageDigest;
import java.security.Security;
import java.security.Signature;
import javax.crypto.Cipher;
import org.bouncycastle.crypto.digests.SM3Digest;
import org.bouncycastle.crypto.engines.AESEngine;
import org.bouncycastle.crypto.engines.SM4Engine;
import org.bouncycastle.crypto.signers.SM2Signer;
import org.bouncycastle.jce.provider.BouncyCastleProvider;
import org.bouncycastle.pqc.jcajce.provider.BouncyCastlePQCProvider;

public class ProviderPositive {
    private byte[] data;

    public void register() {
        Security.addProvider(new BouncyCastleProvider());
        Security.insertProviderAt(new BouncyCastleProvider(), 1);
        Security.getProvider("BC");
        Security.removeProvider("BC");
        BouncyCastlePQCProvider pqc = new BouncyCastlePQCProvider();
    }

    public Signature jcaSm2() throws Exception {
        return Signature.getInstance("SM3withSM2", "BC");
    }

    public Cipher jcaSm4() throws Exception {
        return Cipher.getInstance("SM4/ECB/PKCS5Padding", "BC");
    }

    public MessageDigest jcaSm3() throws Exception {
        return MessageDigest.getInstance("SM3", "BC");
    }

    public byte[] lightweightSign() {
        SM2Signer signer = new SM2Signer();
        signer.init(true, null);
        signer.update(data, 0, data.length);
        return signer.generateSignature();
    }

    public boolean lightweightVerify(byte[] signature) {
        SM2Signer verifier = new SM2Signer();
        verifier.init(false, null);
        return verifier.verifySignature(signature);
    }

    public byte[] lightweightDigest() {
        SM3Digest digest = new SM3Digest();
        byte[] output = new byte[digest.getDigestSize()];
        digest.update(data, 0, data.length);
        digest.doFinal(output, 0);
        return output;
    }

    public void lightweightCiphers() {
        SM4Engine sm4 = new SM4Engine();
        AESEngine aes = new AESEngine();
    }
}
