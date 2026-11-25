package com.example.providerboundary;

import java.security.Provider;
import java.security.Security;
import java.security.Signature;
import org.bouncycastle.jce.provider.BouncyCastleProvider;

public class ProviderBoundary {
    public static class CustomProvider extends Provider {
        public CustomProvider() {
            super("Custom", 1.0, "custom provider");
        }
    }

    private String providerName;

    public void dynamicRegistration() {
        Security.addProvider(new CustomProvider());
        Security.addProvider(new BouncyCastleProvider());
        Security.getProvider(providerName);
    }

    public Signature dynamicProvider(String algorithm, Provider provider) throws Exception {
        return Signature.getInstance(algorithm, provider);
    }

    public Signature aliasProvider(String algorithm) throws Exception {
        return Signature.getInstance(algorithm, "BouncyCastle");
    }
}
