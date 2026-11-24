"""Boundary fixture: module alias resolves to M2Crypto.RSA.load_key."""
import M2Crypto.RSA as RSA

RSA.load_key("private.pem")
