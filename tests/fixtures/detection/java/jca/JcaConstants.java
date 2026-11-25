package demo;

import java.security.Signature;
import javax.crypto.Cipher;
import javax.crypto.SecretKey;
import org.bouncycastle.jce.provider.BouncyCastleProvider;

public class JcaConstants {
    private static final String PREFIX = "AES";
    private static final String TRANSFORM = PREFIX + "/GCM/NoPadding";
    private static final String SIGNATURE = "SHA256" + "withRSA";
    private static final int KEY_BITS = 128 * 2;
    private static final String PROVIDER = "BC";

    void encrypt(byte[] data, SecretKey key, java.security.SecureRandom random) throws Exception {
        Cipher cipher = Cipher.getInstance(TRANSFORM);
        cipher.init(Cipher.ENCRYPT_MODE, key, random);
        cipher.doFinal(data);
    }

    void sign(byte[] data) throws Exception {
        Signature signature = Signature.getInstance(SIGNATURE, PROVIDER);
        signature.initSign(null);
        signature.sign();
    }

    void register() {
        java.security.Security.addProvider(new BouncyCastleProvider());
    }
}
