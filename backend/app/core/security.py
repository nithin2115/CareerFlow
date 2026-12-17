
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError,InvalidHashError


# Argon2 password hasher.
# Uses secure default parameters from argon2-cffi.
password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """
    Hash a plaintext password using Argon2.

    Never store or return the original password.
    """

    if not isinstance(password, str):
        raise TypeError("Password must be a string.")

    return password_hasher.hash(password)


def verify_password(
    password: str,
    stored_password_hash: str,
) -> bool:

    if not isinstance(password, str):
        return False

    if not isinstance(stored_password_hash, str):
        return False

    try:
        return password_hasher.verify(
            stored_password_hash,
            password,
        )

    except (VerificationError, InvalidHashError):
        return False
