
import logging

from hybridization_module.hybridization.key_hybridization_functions import (
    hmac_kdf,
    xorhmac_kdf,
    xoring_kdf,
)
from hybridization_module.model.shared_enums import HybridizationMethod

log = logging.getLogger(__name__)

def hybridize_keys(keys: list[bytes], hybrid_method: HybridizationMethod, chunk_size: int) -> bytes:
    """Hybridizes a list of keys using an specific hybrid_method

    Args:
        keys (list[bytes]): A list with all the keys to hybridize
        hybrid_method (HybridizationMethod): The hybridization method used to hybridize
        chunk_size (int): The size the final hybrid key must be

    Returns:
        bytes: The key that resulted after the hybridization
    """
    log.info("Key generation completed, starting key hybridization proccess using %s.", hybrid_method)

    keys.sort() # We do this to ensure the order of the keys is the same in both modules.
    log.debug("Hybridizing the following keys %s.", keys)

    if len(keys) < 2:
        hybrid_key = keys[0]
        log.info("Only one key was generated, no hibridization is required.")
    elif hybrid_method == HybridizationMethod.XOR:
        hybrid_key = xoring_kdf(keys, chunk_size)
    elif hybrid_method == HybridizationMethod.HMAC:
        hybrid_key = hmac_kdf(keys)
    elif hybrid_method == HybridizationMethod.XORHMAC:
        hybrid_key = xorhmac_kdf(keys, chunk_size)
    else:
        raise ValueError("Unkown hybridization method")

    # Truncate the hybrid key to the specified chunk_size
    if len(hybrid_key) > chunk_size:
        hybrid_key = hybrid_key[:chunk_size]

    log.info("Keys successfully hybridazed")
    return hybrid_key