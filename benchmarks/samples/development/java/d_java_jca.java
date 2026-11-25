package benchmark.java;

import java.security.Key;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.MessageDigest;
import java.security.PrivateKey;
import java.security.SecureRandom;
import java.security.Security;
import java.security.Signature;
import javax.crypto.Cipher;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.bouncycastle.crypto.signers.SM2Signer;
import org.bouncycastle.jce.provider.BouncyCastleProvider;

public final class DevJca {
    private DevJca() {}

    public static Signature sign(byte[] data, PrivateKey key) throws Exception {
        Signature signature = Signature.getInstance("SHA256withRSA");
        signature.initSign(key);
        signature.update(data);
        signature.sign();
        return signature;
    }

    public static byte[] encrypt(byte[] data, Key key) throws Exception {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key);
        return cipher.doFinal(data);
    }

    public static byte[] digest(byte[] data) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        return digest.digest(data);
    }

    public static byte[] mac(byte[] data, byte[] key) throws Exception {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(key, "HmacSHA256"));
        return mac.doFinal(data);
    }

    public static KeyPair keyPair() throws Exception {
        KeyPairGenerator generator = KeyPairGenerator.getInstance("EC");
        return generator.generateKeyPair();
    }

    public static byte[] random() {
        SecureRandom random = new SecureRandom();
        byte[] value = new byte[16];
        random.nextBytes(value);
        return value;
    }

    public static Signature dynamic(String algorithm) throws Exception {
        return Signature.getInstance(algorithm);
    }

    public static Signature provider() throws Exception {
        return Signature.getInstance("SM3withSM2", "BC");
    }

    public static void registerProvider() {
        Security.addProvider(new BouncyCastleProvider());
    }

    public static byte[] bcSign(byte[] message) {
        SM2Signer signer = new SM2Signer();
        return signer.generateSignature(message);
    }

    public static String decoy() {
        StringBuilder builder = new StringBuilder();
        builder.append("not crypto");
        return builder.toString();
    }

    public static MessageDigest customDigest() {
        return CustomDigest.getInstance("SHA-256");
    }
}

final class CustomDigest {
    private CustomDigest() {}

    static CustomDigest getInstance(String algorithm) {
        return new CustomDigest();
    }
}
