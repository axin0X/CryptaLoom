package demo;

import java.security.*;

class Signature {
    static Signature getInstance(String algorithm) {
        return new Signature();
    }

    void initSign(Object key) {}

    byte[] sign() {
        return new byte[0];
    }
}

class WildcardShadow {
    void use() throws Exception {
        Signature signature = Signature.getInstance("SHA256withRSA");
        signature.initSign(null);
        signature.sign();
    }
}
