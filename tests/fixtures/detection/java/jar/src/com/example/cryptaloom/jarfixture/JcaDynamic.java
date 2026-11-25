package com.example.cryptaloom.jarfixture;

import java.security.Signature;

/** A dynamic algorithm string must stay unknown, never guess from the variable name. */
public final class JcaDynamic {
    private JcaDynamic() {}

    public static Signature create(String algorithm) throws Exception {
        return Signature.getInstance(algorithm);
    }
}
