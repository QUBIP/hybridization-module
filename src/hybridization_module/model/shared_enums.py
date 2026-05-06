from enum import Enum, StrEnum
from typing import Self

## Base classes ##

class CaseInsensitiveStrEnum(StrEnum):
    @classmethod
    def _missing_(cls, value: str) -> Self | None:
        if not isinstance(value, str):
            return None

        normalized_value = value.lower()
        for member in cls:
            if member.value.lower() == normalized_value:
                return member

        return None

## Configuration ##

class LogType(CaseInsensitiveStrEnum):
    NONE = "NONE"
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


## Connection coordinaton ##


class ConnectionRole(StrEnum):
    CLIENT = "CLIENT"
    SERVER = "SERVER"


class PeerSessionType(Enum):
    BLINK = 0  # Special command that just makes the peer session server do a roundtrip so it can stop
    SHARE_KSID = 1
    KEY_EXCHANGE = 2


## Key sources ##

class KeyType(StrEnum):
    QKD = "QKD"
    PQC = "PQC"
    CLASSIC_DIFFIE_HELLMAN = "DH"

class KeySourceOperation(StrEnum):
    OPEN_CONNECT = "OPEN_CONNECT"
    GET_KEY = "GET_KEY"
    CLOSE = "CLOSE"


## Query parameters ##


class HybridizationMethod(CaseInsensitiveStrEnum):
    XOR = "xoring"
    HMAC = "hmac"
    XORHMAC = "xorhmac"


class KeyExtractionAlgorithm(CaseInsensitiveStrEnum):

    #### QKD ####

    QKD = "QKD"

    #### PQC ####

    ### Inherited from liboqs ###

    BIKE_L1 = "BIKE-L1"
    BIKE_L3 = "BIKE-L3"
    BIKE_L5 = "BIKE-L5"

    MCELIECE348864 = "Classic-McEliece-348864"
    MCELIECE460896 = "Classic-McEliece-460896"
    MCELIECE6688128 = "Classic-McEliece-6688128"
    MCELIECE6960119 = "Classic-McEliece-6960119"
    MCELIECE8192128 = "Classic-McEliece-8192128"

    MCELIECE348864_F = "Classic-McEliece-348864f"
    MCELIECE460896_F = "Classic-McEliece-460896f"
    MCELIECE6688128_F = "Classic-McEliece-6688128f"
    MCELIECE6960119_F = "Classic-McEliece-6960119f"
    MCELIECE8192128_F = "Classic-McEliece-8192128f"

    HQC_128 = "HQC-128"
    HQC_192 = "HQC-192"
    HQC_256 = "HQC-256"

    KYBER512 = "Kyber512"
    KYBER768 = "Kyber768"
    KYBER1024 = "Kyber1024"

    ML_KEM512 = "ML-KEM-512"
    ML_KEM768 = "ML-KEM-768"
    ML_KEM1024 = "ML-KEM-1024"

    SNTRUP761 = "sntrup761"

    FRODO_KEM_640_AES = "FrodoKEM-640-AES"
    FRODO_KEM_976_AES = "FrodoKEM-976-AES"
    FRODO_KEM_1344_AES = "FrodoKEM-1344-AES"

    FRODO_KEM_640_SHAKE = "FrodoKEM-640-SHAKE"
    FRODO_KEM_976_SHAKE = "FrodoKEM-976-SHAKE"
    FRODO_KEM_1344_SHAKE = "FrodoKEM-1344-SHAKE"

    #### Classic ####

    DIFFIE_HELLMAN = "Diffie-Hellman"


## API Status Codes ##

class Etsi004V2_1Status(Enum): # noqa: N801

    UNKNOWN_ERROR = -1
    SUCCESSFUL = 0
    PEER_NOT_CONNECTED = 1
    GK_INSUFFICIENT_KEY = 2
    GK_PEER_APP_NOT_CONNECTED = 3
    NO_QKD_AVAILABLE = 4
    OC_KSID_IN_USE = 5
    TIMEOUT_ERROR = 6
    OC_QOS_COULD_NOT_BE_MET = 7
    GK_METADATA_SIZE_INSUFFICIENT = 8
