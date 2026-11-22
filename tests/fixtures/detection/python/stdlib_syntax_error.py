# -*- coding: utf-8 -*-
# Python 2 syntax on purpose: this module cannot be parsed by Python 3, so the
# detector must fall back to identifier tokens. Every hit from this file has to
# be a C0 candidate, and comments and string literals must still not count.
import hashlib
import hmac

print "fingerprint:", hashlib.md5("data").hexdigest()
digest = hashlib.sha256("data").digest()
signature = hmac.new("key", "message", "sha256").digest()

# The next two lines mention APIs that must NOT be reported:
# hashlib.sha512("data")
BANNER = "hashlib.sha3_256 is only mentioned in this string"

print digest, signature, BANNER
