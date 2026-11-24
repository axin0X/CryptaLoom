"""python-jose public API surface."""
from jose import jws, jwt

token = jwt.encode({"sub": "demo"}, "secret", algorithm="HS256")
jwt.decode(token, "secret", algorithms=["HS256"])
signature = jws.sign(b"payload", "secret", algorithm="HS256")
jws.verify(signature, "secret", algorithms=["HS256"])
