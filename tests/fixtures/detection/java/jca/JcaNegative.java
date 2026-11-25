package com.example.notcrypto;

/**
 * Project-local classes deliberately reuse JCA names. Without an import or a
 * fully-qualified receiver, these calls must not be attributed to java.security
 * or javax.crypto rules.
 */
public class JcaNegative {
    static class Signature {
        static Signature getInstance(String algorithm) {
            return new Signature();
        }

        void initSign(Object key) {
        }

        void update(byte[] data) {
        }

        byte[] sign() {
            return new byte[0];
        }
    }

    static class Cipher {
        static Cipher getInstance(String transformation) {
            return new Cipher();
        }

        void init(int mode, Object key) {
        }

        byte[] doFinal(byte[] data) {
            return data;
        }
    }

    static class MessageDigest {
        static MessageDigest getInstance(String algorithm) {
            return new MessageDigest();
        }

        byte[] digest() {
            return new byte[0];
        }
    }

    void useLocalTypes() {
        Signature.getInstance("SHA256withRSA").sign();
        Cipher.getInstance("AES/GCM/NoPadding").doFinal(new byte[0]);
        MessageDigest.getInstance("SHA-256").digest();
    }

    Object factory() {
        return new Object();
    }

    void unrelated() {
        factory().toString();
    }
}
