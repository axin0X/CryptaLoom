"""PyJWT public API surface."""
import jwt

token = jwt.encode({"sub": "demo"}, "secret", algorithm="HS256")
jwt.decode(token, "secret", algorithms=["HS256"])
