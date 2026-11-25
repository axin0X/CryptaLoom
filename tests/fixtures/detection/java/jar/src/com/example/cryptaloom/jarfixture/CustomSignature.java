package com.example.cryptaloom.jarfixture;

/** Same simple name as a JCA class but in a project package: must not be attributed to JCA. */
public final class CustomSignature {
    private CustomSignature() {}

    public static CustomSignature getInstance(String algorithm) {
        return new CustomSignature();
    }
}
