"""Boundary fixture: imported alias resolves to rsa.newkeys."""
from rsa import newkeys as generate_keys

generate_keys(2048)
