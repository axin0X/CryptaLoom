package com.example.crypto;

import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.List;

/** Structural fixture for v1.4.1. No crypto rule should fire yet. */
public final class Structure {
    private static final String LABEL = "structural";
    private final SecureRandom random;
    private final List<String> values = new ArrayList<>();

    public Structure(SecureRandom random) {
        this.random = random;
    }

    public String describe(String prefix) {
        StringBuilder builder = new StringBuilder(prefix);
        builder.append(LABEL);
        for (String value : values) {
            builder.append(value);
        }
        return builder.toString();
    }

    public byte[] randomBytes(int length) {
        byte[] bytes = new byte[length];
        random.nextBytes(bytes);
        return bytes;
    }

    public Runnable task() {
        return () -> values.add("lambda");
    }

    record Pair(String left, String right) {
    }

    static class Nested {
        Object make() {
            return new Object();
        }
    }
}
