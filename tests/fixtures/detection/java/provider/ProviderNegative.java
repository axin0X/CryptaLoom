package com.example.notprovider;

/** Reused provider names without imports must not be attributed to JCA/BC. */
public class ProviderNegative {
    static class Security {
        static void addProvider(Object provider) {
        }

        static Object getProvider(String name) {
            return null;
        }
    }

    static class BouncyCastleProvider {
        BouncyCastleProvider() {
        }
    }

    static class SM2Signer {
        byte[] generateSignature() {
            return new byte[0];
        }
    }

    void useLocalTypes() {
        Security.addProvider(new BouncyCastleProvider());
        Security.getProvider("BC");
        new SM2Signer().generateSignature();
    }
}
