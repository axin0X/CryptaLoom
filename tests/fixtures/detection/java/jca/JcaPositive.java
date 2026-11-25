package com.example.crypto;

import java.security.Key;
import java.security.KeyFactory;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.MessageDigest;
import java.security.PrivateKey;
import java.security.PublicKey;
import java.security.SecureRandom;
import java.security.Signature;
import java.security.spec.KeySpec;
import javax.crypto.Cipher;
import javax.crypto.KeyAgreement;
import javax.crypto.Mac;
import javax.crypto.SecretKey;
import javax.crypto.SecretKeyFactory;

public class JcaPositive {
    private static final String DIGEST_ALGORITHM = "SHA-256";
    private PrivateKey privateKey;
    private PublicKey publicKey;
    private Key key;
    private SecretKey secretKey;
    private byte[] data;

    public byte[] sign() throws Exception {
        Signature signer = Signature.getInstance("SHA256withRSA");
        signer.initSign(privateKey);
        signer.update(data);
        return signer.sign();
    }

    public boolean verify(byte[] signatureBytes) throws Exception {
        Signature verifier = Signature.getInstance("SHA256withECDSA");
        verifier.initVerify(publicKey);
        verifier.update(data);
        return verifier.verify(signatureBytes);
    }

    public byte[] encrypt() throws Exception {
        Cipher encryptor = Cipher.getInstance("AES/GCM/NoPadding");
        encryptor.init(Cipher.ENCRYPT_MODE, secretKey);
        encryptor.update(data);
        return encryptor.doFinal(data);
    }

    public byte[] decryptRsa() throws Exception {
        Cipher decryptor = Cipher.getInstance("RSA/ECB/OAEPWithSHA-256AndMGF1Padding");
        decryptor.init(Cipher.DECRYPT_MODE, privateKey);
        return decryptor.doFinal(data);
    }

    public byte[] digest() throws Exception {
        MessageDigest digest = MessageDigest.getInstance(DIGEST_ALGORITHM);
        digest.update(data);
        return digest.digest();
    }

    public byte[] mac() throws Exception {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(secretKey);
        mac.update(data);
        return mac.doFinal();
    }

    public byte[] agree(Key peerKey) throws Exception {
        KeyAgreement agreement = KeyAgreement.getInstance("ECDH");
        agreement.init(privateKey);
        agreement.doPhase(peerKey, true);
        return agreement.generateSecret();
    }

    public KeyPair generate() throws Exception {
        KeyPairGenerator generator = KeyPairGenerator.getInstance("EC");
        generator.initialize(256);
        return generator.generateKeyPair();
    }

    public PublicKey convert(KeySpec spec) throws Exception {
        KeyFactory factory = KeyFactory.getInstance("EC");
        return factory.generatePublic(spec);
    }

    public PrivateKey convertPrivate(KeySpec spec) throws Exception {
        KeyFactory factory = KeyFactory.getInstance("EC");
        return factory.generatePrivate(spec);
    }

    public SecretKey derive(KeySpec spec) throws Exception {
        SecretKeyFactory factory = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256");
        return factory.generateSecret(spec);
    }

    public byte[] random() {
        SecureRandom random = new SecureRandom();
        byte[] bytes = new byte[32];
        random.setSeed(42L);
        random.nextBytes(bytes);
        random.generateSeed(16);
        return bytes;
    }

    public Signature dynamicSignature(String algorithm) throws Exception {
        return Signature.getInstance(algorithm);
    }
}
