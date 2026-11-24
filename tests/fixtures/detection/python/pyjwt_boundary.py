"""Boundary fixture: imported function alias resolves to jwt.encode/decode."""
from jwt import encode as make_token
from jwt import decode as read_token

token = make_token({"sub": "demo"}, "secret", algorithm="HS256")
read_token(token, "secret", algorithms=["HS256"])
