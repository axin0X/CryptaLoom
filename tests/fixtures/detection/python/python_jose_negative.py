"""Negative fixture: local token helpers, no python-jose import."""
class LocalTokens:
    def encode(self, payload):
        return payload

    def decode(self, token):
        return token


tokens = LocalTokens()
tokens.encode({"sub": "demo"})
tokens.decode("token")
