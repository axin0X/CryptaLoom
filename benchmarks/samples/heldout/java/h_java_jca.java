package benchmark.java.heldout;

import java.security.Key;
import java.security.MessageDigest;
import java.security.Signature;
import javax.crypto.Cipher;
import javax.crypto.Mac;
import org.bouncycastle.crypto.digests.SM3Digest;

public final class HeldoutJca {
    private HeldoutJca() {}

    public static byte[] verify(byte[] data, java.security.PublicKey key) throws Exception {
        Signature signature = Signature.getInstance("SHA512withECDSA");
        signature.initVerify(key);
        signature.update(data);
        return data;
    }

    public static byte[] decrypt(byte[] data, Key key) throws Exception {
        Cipher cipher = Cipher.getInstance("SM4/CBC/PKCS5Padding", "BC");
        cipher.init(Cipher.DECRYPT_MODE, key);
        return cipher.doFinal(data);
    }

    public static byte[] digest(byte[] data) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SM3");
        return digest.digest(data);
    }

    public static byte[] mac(byte[] data, byte[] key) throws Exception {
        Mac mac = Mac.getInstance("HmacSHA512");
        mac.init(new javax.crypto.spec.SecretKeySpec(key, "HmacSHA512"));
        return mac.doFinal(data);
    }

    public static byte[] sm3(byte[] data) {
        SM3Digest digest = new SM3Digest();
        byte[] output = new byte[32];
        digest.doFinal(output, 0);
        return output;
    }

    public static Signature dynamic(String algorithm) throws Exception {
        return Signature.getInstance(algorithm);
    }
}
