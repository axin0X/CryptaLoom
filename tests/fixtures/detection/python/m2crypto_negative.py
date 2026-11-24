"""Negative fixture: local loaders, no M2Crypto import."""
class LocalLoader:
    def load_key(self, path):
        return path

    def load_cert(self, path):
        return path


loader = LocalLoader()
loader.load_key("private.pem")
loader.load_cert("cert.pem")
