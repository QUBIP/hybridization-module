

from hybridization_module.key_generation.key_source_interface import KeySource
from hybridization_module.key_generation.sources.classic_dh_source import ClassicDiffieHellmanSource
from hybridization_module.key_generation.sources.pqc_source import PQCSource
from hybridization_module.key_generation.sources.qkd_source import QKDSource
from hybridization_module.model.config import PeerInfo
from hybridization_module.model.converters import KEY_ALGORITHM_TO_KEY_TYPE
from hybridization_module.model.exceptions import KeyAlgorithmNotImplementedError
from hybridization_module.model.requests import OpenConnectUriParameters
from hybridization_module.model.shared_enums import ConnectionRole, KeyExtractionAlgorithm, KeyType
from hybridization_module.model.shared_types import NetworkAddress
from hybridization_module.peer_connector.connector_interface import PeerConnectionManager


class KeySourceFactory():

    def __init__(
        self,
        peer_info: PeerInfo,
        connection_role: ConnectionRole,
        peer_manager: PeerConnectionManager,
        uri_params: OpenConnectUriParameters,
        qkd_address: NetworkAddress,
        ) -> None:

        self.peer = peer_info
        self.connection_role = connection_role
        self.peer_manager = peer_manager
        self.uri_params = uri_params
        self.qkd_address = qkd_address

        self.source_id_counter: int = 0


    def build_key_source(self, key_algorithm: KeyExtractionAlgorithm) -> KeySource:
        key_type = KEY_ALGORITHM_TO_KEY_TYPE[key_algorithm]
        source_id = self.source_id_counter
        self.source_id_counter += 1

        if key_type == KeyType.QKD:
            return QKDSource(source_id, self.uri_params, self.qkd_address)

        elif key_type == KeyType.PQC:
            return PQCSource(
                source_id=source_id,
                peer_manager=self.peer_manager,
                peer_address=self.peer.address,
                role=self.connection_role,
                kem_algorithm=key_algorithm,
            )

        elif key_type == KeyType.CLASSIC_DIFFIE_HELLMAN:
            return ClassicDiffieHellmanSource(
                source_id=source_id,
                peer_manager=self.peer_manager,
                peer_address=self.peer.address,
                role=self.connection_role,
            )

        else:
            raise KeyAlgorithmNotImplementedError(key_algorithm)