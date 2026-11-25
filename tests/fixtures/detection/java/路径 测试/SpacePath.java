package com.example.crypto;

import java.security.MessageDigest;

public class SpacePath {
    public MessageDigest digest() throws Exception {
        return MessageDigest.getInstance("SHA-256");
    }
}
