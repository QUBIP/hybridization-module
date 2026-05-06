
import hashlib
import hmac

from hybridization_module.utils import key_formatting

## XOR ##

def xoring_kdf(keys: list[bytes], chunk_size: int) -> bytes:
    """
    Derives a key using XOR operation between two input keys.

    Args:
        keys (list[bytes]): An list with all the keys to hybridize.

    Returns:
        bytes: The derived key resulting from the XOR operation.

    Raises:
        ValueError: If the keys are not of the same length.
    """

    derived_key: bytes = key_formatting.enforce_key_size(keys[0], chunk_size)

    for key in keys[1:]:
        key_formatted = key_formatting.enforce_key_size(key, chunk_size)

        derived_key = bytes(a ^ b for a, b in zip(derived_key, key_formatted))

    return derived_key


## HMAC ##

def hmac_kdf(keys: list[bytes]) -> bytes:
    """
    Derives a key using HMAC with SHA-256, one of the keys is the message to hash
    and the other is the HMAC key.

    Args:
        keys (list[bytes]): An list with all the keys to hybridize.

    Returns:
        bytes: The derived key using HMAC.

    Raises:
        ValueError: If the salt is empty.
    """

    salt = keys[0]

    derived_key = hmac.new(salt, b''.join(keys[1:]), hashlib.sha256).digest()

    return derived_key


## XORHMAC ##

def xorhmac_kdf(keys: list[bytes], chunk_size: int) -> bytes:
    """
    Derives a key by first applying hmac both ways and then applies xor with the hashes.

    Args:
        keys (list[bytes]): An list with all the keys to hybridize.

    Returns:
        bytes: The derived key using the combination of XOR and HMAC.

    Raises:
        ValueError: If the keys are not of the same length for XOR.
    """

    # Use the existing hmac_kdf function to apply HMAC
    hmac_results = []

    copied_keys = keys.copy() # We don't want to change the order of the original list
    hmac_results.append(hmac_kdf(copied_keys))

    copied_keys.reverse()
    hmac_results.append(hmac_kdf(copied_keys))

    # Perform XOR derivation using the existing xoring function
    derived_key = xoring_kdf(hmac_results, chunk_size)

    return derived_key
