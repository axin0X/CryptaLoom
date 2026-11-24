"""Negative fixture: local codec helpers, no PyJWT import."""
class LocalCodec:
    def encode(self, payload):
        return payload

    def decode(self, token):
        return token


codec = LocalCodec()
codec.encode({"sub": "demo"})
codec.decode("token")
