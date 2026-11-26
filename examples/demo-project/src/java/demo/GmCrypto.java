package demo;

import java.nio.charset.StandardCharsets;
import java.security.Security;

import org.bouncycastle.crypto.digests.SM3Digest;
import org.bouncycastle.crypto.engines.SM4Engine;
import org.bouncycastle.crypto.params.KeyParameter;
import org.bouncycastle.crypto.params.ParametersWithID;
import org.bouncycastle.crypto.params.PrivateKeyParameters;
import org.bouncycastle.crypto.params.PublicKeyParameters;
import org.bouncycastle.crypto.signers.SM2Signer;
import org.bouncycastle.jce.provider.BouncyCastleProvider;

/**
 * CryptaLoom demo: Chinese commercial cryptography through Bouncy Castle.
 *
 * <p>Static fixture only. The byte arrays and identifiers are placeholders,
 * not real keys, certificates or production parameters.</p>
 */
public final class GmCrypto {
    private GmCrypto() {
    }

    public static void registerProvider() {
        Security.addProvider(new BouncyCastleProvider());
    }

    public static byte[] sm3(byte[] data) {
        SM3Digest digest = new SM3Digest();
        digest.update(data, 0, data.length);
        byte[] output = new byte[digest.getDigestSize()];
        digest.doFinal(output, 0);
        return output;
    }

    public static byte[] sm4(byte[] key, byte[] data, boolean encrypt) {
        SM4Engine engine = new SM4Engine();
        engine.init(encrypt, new KeyParameter(key));
        byte[] output = new byte[engine.getOutputSize(data.length)];
        engine.processBlock(data, 0, data.length, output, 0);
        return output;
    }

    public static byte[] sm2Sign(PrivateKeyParameters key, byte[] message) {
        SM2Signer signer = new SM2Signer();
        signer.init(true, new ParametersWithID(key, "demo-id".getBytes(StandardCharsets.UTF_8)));
        signer.update(message, 0, message.length);
        return signer.generateSignature();
    }

    public static boolean sm2Verify(PublicKeyParameters key, byte[] message, byte[] signature) {
        SM2Signer signer = new SM2Signer();
        signer.init(false, key);
        signer.update(message, 0, message.length);
        return signer.verifySignature(signature);
    }
}
