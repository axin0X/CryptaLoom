package demo;

import javax.crypto.Cipher;

/** UI smoke fixture: a runtime-selected algorithm stays unknown; it is not guessed. */
public final class DynamicAlgorithm {
    private DynamicAlgorithm() {
    }

    public static Cipher choose(String algorithm) throws Exception {
        return Cipher.getInstance(algorithm);
    }
}
