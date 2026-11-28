package demo;

import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.MessageDigest;
import java.security.Signature;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;

/**
 * UI smoke fixture: JCA/JCE usage, including intentionally weak choices.
 *
 * <p>Static fixture only; nothing here is executed or key material.</p>
 */
public final class JcaCrypto {
    private JcaCrypto() {
    }

    public static byte[] aesCbcEncrypt(Cipher cipher, byte[] data) throws Exception {
        cipher = Cipher.getInstance("AES/CBC/PKCS5Padding");
        cipher.init(Cipher.ENCRYPT_MODE, KeyGenerator.getInstance("AES").generateKey());
        return cipher.doFinal(data);
    }

    public static byte[] md5Digest(byte[] data) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("MD5");
        digest.update(data);
        return digest.digest();
    }

    public static byte[] sha1withRsaSign(byte[] data) throws Exception {
        KeyPairGenerator generator = KeyPairGenerator.getInstance("RSA");
        generator.initialize(2048);
        KeyPair pair = generator.generateKeyPair();
        Signature signature = Signature.getInstance("SHA1withRSA");
        signature.initSign(pair.getPrivate());
        signature.update(data);
        return signature.sign();
    }

    public static byte[] desedeEncrypt(byte[] data) throws Exception {
        Cipher cipher = Cipher.getInstance("DESede/CBC/PKCS5Padding");
        cipher.init(Cipher.ENCRYPT_MODE, KeyGenerator.getInstance("DESede").generateKey());
        return cipher.doFinal(data);
    }
}
