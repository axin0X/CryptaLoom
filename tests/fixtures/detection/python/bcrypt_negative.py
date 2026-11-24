"""Negative fixture: local password helpers, no bcrypt import."""
def hashpw(password, salt):
    return password + salt


def gensalt():
    return b"salt"


def checkpw(password, digest):
    return True


hashpw(b"password", gensalt())
checkpw(b"password", b"digest")
