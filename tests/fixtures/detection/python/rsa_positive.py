"""Python rsa public API surface."""
import rsa

public_key, private_key = rsa.newkeys(2048)
signature = rsa.sign(b"payload", private_key, "SHA-256")
rsa.verify(b"payload", signature, public_key)
ciphertext = rsa.encrypt(b"payload", public_key)
rsa.decrypt(ciphertext, private_key)
