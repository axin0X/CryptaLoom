package com.example.boundary;

import java.security.MessageDigest;
import java.security.Signature;
import javax.crypto.Cipher;
import javax.crypto.Mac;

public class JcaBoundary {
    private byte[] data;

    public Signature dynamicAlgorithm(String algorithm) throws Exception {
        return Signature.getInstance(algorithm);
    }

    public MessageDigest dynamicDigest(String algorithm) throws Exception {
        return MessageDigest.getInstance(algorithm);
    }

    public byte[] noInit(byte[] cipherText) throws Exception {
        Cipher cipher = Cipher.getInstance("AES/CBC/PKCS5Padding");
        return cipher.doFinal(cipherText);
    }

    public Mac macWithoutFactory(String algorithm) throws Exception {
        String selected = algorithm;
        return Mac.getInstance(selected);
    }
}
