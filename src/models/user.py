"""Part 1 - password hashing for user accounts (PBKDF2-SHA256)."""
import hashlib, hmac, secrets

def password_hash(password):
    salt = secrets.token_bytes(16)
    rounds = 260000
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, rounds)
    return f'pbkdf2_sha256${rounds}${salt.hex()}${digest.hex()}'

def verify_password(password, encoded):
    try:
        _, rounds, salt, digest = encoded.split('$')
        test = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), int(rounds))
        return hmac.compare_digest(test, bytes.fromhex(digest))
    except Exception:
        return False
