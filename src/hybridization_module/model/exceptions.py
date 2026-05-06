# kdfix/utils/exceptions.py

from hybridization_module.model.shared_enums import Etsi004V2_1Status, KeyExtractionAlgorithm


class KeyAlgorithmNotImplementedError(Exception):
    """Exception for cases in which a key algorithm is known
    but the current implementation does not support it."""

    def __init__(self, key_algorithm: KeyExtractionAlgorithm) -> None:
        self.message = f"The implementation of the current configuration does not support the algorithm {key_algorithm}."
        super().__init__(self.message)

class QkdError(Exception):
    """Base exception for QKD-related errors."""
    pass

class PqcError(Exception):
    """Base exception for PQC-related errors."""
    pass

class PeerNotConnectedError(QkdError):
    """Exception raised when peer is not connected."""
    pass

class InsufficientKeyError(QkdError):
    """Exception raised when GET_KEY fails due to insufficient key availability."""
    pass

class PeerApplicationNotConnectedError(QkdError):
    """Exception raised when peer application is not connected."""
    pass

class NoQKDConnectionError(QkdError):
    """Exception raised when no QKD connection is available."""
    pass

class KSIDInUseError(QkdError):
    """Exception raised when the KSID is already in use."""
    pass

class TimeoutError(QkdError):
    """Exception raised when a timeout occurs."""
    pass

class QoSSettingsError(QkdError):
    """Exception raised when QoS settings could not be met."""
    pass

class MetadataSizeError(QkdError):
    """Exception raised when the metadata buffer size is insufficient."""
    pass


def check_status(status_code: Etsi004V2_1Status) -> None:
    """
    Check the status code from the KMS response and raise appropriate exceptions.

    Args:
        status_code (int): The status code returned by the KMS.

    Raises:
        QKDException: Based on the status code.
    """
    if status_code == Etsi004V2_1Status.SUCCESSFUL:
        return  # Success, no error to raise
    elif status_code == Etsi004V2_1Status.PEER_NOT_CONNECTED:
        raise PeerNotConnectedError("Connection successful, but peer is not connected.")
    elif status_code == Etsi004V2_1Status.GK_INSUFFICIENT_KEY:
        raise InsufficientKeyError("GET_KEY failed due to insufficient key availability.")
    elif status_code == Etsi004V2_1Status.GK_PEER_APP_NOT_CONNECTED:
        raise PeerApplicationNotConnectedError("GET_KEY failed because peer application is not connected.")
    elif status_code == Etsi004V2_1Status.NO_QKD_AVAILABLE:
        raise NoQKDConnectionError("No QKD connection is available.")
    elif status_code == Etsi004V2_1Status.OC_KSID_IN_USE:
        raise KSIDInUseError("OPEN_CONNECT failed because the KSID is already in use.")
    elif status_code == Etsi004V2_1Status.TIMEOUT_ERROR:
        raise TimeoutError("The call failed due to the specified TIMEOUT.")
    elif status_code == Etsi004V2_1Status.OC_QOS_COULD_NOT_BE_MET:
        raise QoSSettingsError("OPEN failed because requested QoS settings could not be met.")
    elif status_code == Etsi004V2_1Status.GK_METADATA_SIZE_INSUFFICIENT:
        raise MetadataSizeError("GET_KEY failed because the metadata buffer size is insufficient.")
    else:
        raise QkdError(f"Unknown error with status code {status_code}.")
