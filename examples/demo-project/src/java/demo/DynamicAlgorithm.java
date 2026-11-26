package demo;

import javax.crypto.Cipher;

/** Demo: a runtime-selected algorithm remains unknown; it is not guessed. */
public final class DynamicAlgorithm {
    private DynamicAlgorithm() {
    }

    public static Cipher choose(String algorithm) throws Exception {
        return Cipher.getInstance(algorithm);
    }
}
