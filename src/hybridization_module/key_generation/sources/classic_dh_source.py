# Diffie-Hellman source

import logging
import socket
from uuid import uuid4

from Crypto.Hash import SHAKE128
from Crypto.Protocol import DH
from Crypto.PublicKey import ECC

from hybridization_module.key_generation.key_source_interface import KeySource
from hybridization_module.model.requests import OpenConnectQos
from hybridization_module.model.shared_enums import (
    ConnectionRole,
    KeyExtractionAlgorithm,
    KeyType,
    PeerSessionType,
)
from hybridization_module.model.shared_types import NetworkAddress, PeerSessionReference
from hybridization_module.peer_connector.connector_interface import PeerConnectionManager
from hybridization_module.utils.io_utils import receive_nbytes

log = logging.getLogger(__name__)

class ClassicDiffieHellmanSource(KeySource):
    def __init__(
        self,
        peer_manager: PeerConnectionManager,
        peer_address: NetworkAddress,
        role: ConnectionRole,
        appearance_index: int = 0,
        ) -> None:
        """
        Initializes the Diffie-Hellman source.

        Args:
            peer_manager (PeerConnectionManager): The peer connection manager of the hybridization module.
            peer_addres (NetworkAddress): The address of the hybridization with which the key is going to be generated.
            role (ConnectionRole): The role the local hybridization module is going to take in the connection.
            appearance_index (int): The number of ClassicDiffieHellmanSource in the session when this source was created.
        """
        self.id: str = f"{self.get_key_type()}-{uuid4()}"
        log.debug("Initializing Classic Diffie-Hellman source with id: %s", self.id)

        self.peer_manager: PeerConnectionManager = peer_manager
        self.peer_address: NetworkAddress = peer_address
        self.appearance_index: int = appearance_index
        self.role: ConnectionRole = role
        self.key_stream_id: str = None
        self.secure_socket: socket.socket = None

        log.debug("Configuration loaded:")
        log.debug("Role=%s", role)
        log.debug("Appearance_index=%s", self.appearance_index)

    @classmethod
    def get_key_type(cls) -> KeyType:
        return KeyType.CLASSIC_DIFFIE_HELLMAN

    def get_id(self) -> str:
        return self.id

    ### Open Connect ###

    def open_connect(self, hybrid_ksid: str, qos: OpenConnectQos, timeout: int = 10) -> None:
        """Implements the open_connect method from KeySource.

        Starts the socket connection between the peers so that they can exchange Diffie-Hellman public keys.
        """

        peer_session_id = PeerSessionReference.get_key_exchange_session_id(KeyExtractionAlgorithm.DIFFIE_HELLMAN, self.appearance_index, hybrid_ksid)
        peer_session_ref = PeerSessionReference(type=PeerSessionType.KEY_EXCHANGE, id=peer_session_id)
        self.secure_socket = self.peer_manager.connect_peer(peer_session_ref, self.role, self.peer_address)
        self.key_stream_id = hybrid_ksid

    ### Get Key ###

    def _key_derivation_function(self, x: bytes) -> bytes:
        return SHAKE128.new(x).read(32)

    def _exchange_public_keys(self, encoded_local_public_key: bytes) -> ECC.EccKey:
        key_lenght = len(encoded_local_public_key)

        if self.role == ConnectionRole.CLIENT:
            log.debug("Sending public key to the peer.")
            self.secure_socket.sendall(encoded_local_public_key)

            log.debug("Waiting for peer's public key.")
            encoded_peer_public_key = receive_nbytes(self.secure_socket, key_lenght)
        elif self.role == ConnectionRole.SERVER:
            log.debug("Waiting for peer's public key.")
            encoded_peer_public_key = receive_nbytes(self.secure_socket, key_lenght)

            log.debug("Sending public key to the peer.")
            self.secure_socket.sendall(encoded_local_public_key)
        else:
            raise ValueError(f"Invalid role: must be {ConnectionRole.CLIENT} or {ConnectionRole.SERVER}")

        return ECC.import_key(encoded_peer_public_key)

    def get_key(self, retries: int = 5, timeout: int = 10) -> bytes:
        """Implements the get_key method from KeySource.

        Performs the key exchange process based on the role.
        - CLIENT: Generates keypair, sends public key, and receives ciphertext to get the shared secret
        - SERVER: Receives public key from the secure socket and sends the ciphertext.

        Raises:
            Exception: If the key exchange fails after all retries.
        """

        self.secure_socket.settimeout(timeout)

        if not self.secure_socket:
            raise Exception("Secure socket not established")

        try:
            local_private_key = ECC.generate(curve="p256")
            encoded_local_public_key = local_private_key.public_key().export_key(format="PEM").encode()

            peer_public_key = self._exchange_public_keys(encoded_local_public_key)
            log.debug("Received peer's public key")

            return DH.key_agreement(static_priv=local_private_key, static_pub=peer_public_key, kdf=self._key_derivation_function)
        except Exception as e:
            log.error("Failure Getting key in %s (KSID: %s): %s", self.id, self.key_stream_id, e)
            raise e


    ### Close ###

    def close(self) -> None:
        """Implements the close method from KeySource.

        Closes the socket connection.
        """
        if self.secure_socket:
            try:
                self.secure_socket.close()
                log.debug("%s socket connection closed", self.id)
            except Exception as e:
                log.error("Failed to close the connection for %s: %s", self.id, e)
            finally:
                self.secure_socket = None
