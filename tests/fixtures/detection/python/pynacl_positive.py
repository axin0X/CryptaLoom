from nacl.public import Box, PrivateKey, PublicKey, SealedBox
from nacl.secret import SecretBox
from nacl.signing import SigningKey, VerifyKey


def pynacl_positive() -> None:
    key = b"k" * 32
    seed = b"s" * 32
    SecretBox(key)
    SigningKey(seed)
    SigningKey.generate()
    VerifyKey(bytes(32))
    PrivateKey(seed)
    PrivateKey.generate()
    PublicKey(bytes(32))
    Box(PrivateKey(seed), PublicKey(bytes(32)))
    SealedBox(PublicKey(bytes(32)))
