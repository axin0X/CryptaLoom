package demo;

import org.bouncycastle.crypto.agreement.X25519Agreement;
import org.bouncycastle.crypto.encodings.OAEPEncoding;
import org.bouncycastle.crypto.engines.AESEngine;
import org.bouncycastle.crypto.engines.RSAEngine;
import org.bouncycastle.crypto.engines.SM2Engine;
import org.bouncycastle.crypto.modes.GCMBlockCipher;
import org.bouncycastle.crypto.params.AEADParameters;
import org.bouncycastle.crypto.params.ParametersWithRandom;
import org.bouncycastle.crypto.signers.Ed25519Signer;

public class JavaHighFrequencyBcPositive {
    void use(byte[] data, byte[] key) throws Exception {
        SM2Engine sm2 = new SM2Engine();
        sm2.init(true, new ParametersWithRandom(null));
        sm2.processBlock(data, 0, data.length);

        GCMBlockCipher gcm = new GCMBlockCipher(new AESEngine());
        gcm.init(true, new AEADParameters(null, 128, new byte[12]));
        gcm.processBlock(data, 0, data.length);

        OAEPEncoding oaep = new OAEPEncoding(new RSAEngine());
        oaep.processBlock(data, 0, data.length);

        Ed25519Signer signer = new Ed25519Signer();
        signer.generateSignature();

        X25519Agreement agreement = new X25519Agreement();
        agreement.calculateAgreement(null, key, 0);
    }
}
