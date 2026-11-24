"""Boundary fixture: module alias resolves to jose.jwt.encode."""
import jose.jwt as jwt_module

jwt_module.encode({"sub": "demo"}, "secret", algorithm="HS256")
