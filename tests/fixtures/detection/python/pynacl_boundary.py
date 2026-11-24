from nacl.secret import SecretBox


def shadowed() -> object:
    class SecretBox:
        def __init__(self, value: bytes) -> None:
            self.value = value

    return SecretBox(b"k" * 32)


def dynamic() -> object:
    import nacl.secret

    return getattr(nacl.secret, "SecretBox")(b"k" * 32)
