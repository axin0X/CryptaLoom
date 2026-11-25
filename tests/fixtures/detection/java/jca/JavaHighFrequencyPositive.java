package demo;

import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.security.CertificateFactory;
import java.security.KeyStore;
import javax.crypto.Cipher;
import javax.crypto.CipherInputStream;
import javax.crypto.CipherOutputStream;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.IvParameterSpec;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;
import javax.net.ssl.SSLContext;

public class JavaHighFrequencyPositive {
    void use(InputStream in, OutputStream out, byte[] bytes, char[] password) throws Exception {
        KeyGenerator keyGenerator = KeyGenerator.getInstance("AES");
        keyGenerator.init(256);
        SecretKey key = keyGenerator.generateKey();

        KeyStore keyStore = KeyStore.getInstance("PKCS12");
        keyStore.load(new ByteArrayInputStream(bytes), password);

        CertificateFactory factory = CertificateFactory.getInstance("X.509");
        factory.generateCertificate(new ByteArrayInputStream(bytes));

        SSLContext context = SSLContext.getInstance("TLSv1.3");
        context.init(null, null, null);

        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key);
        CipherInputStream input = new CipherInputStream(in, cipher);
        CipherOutputStream output = new CipherOutputStream(out, cipher);

        SecretKeySpec secretKeySpec = new SecretKeySpec(bytes, "AES");
        IvParameterSpec iv = new IvParameterSpec(new byte[12]);
        PBEKeySpec pbe = new PBEKeySpec(password);
    }
}
