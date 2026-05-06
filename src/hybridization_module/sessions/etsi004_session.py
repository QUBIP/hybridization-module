#kdfix/interface/interface_etsi004.py


import collections
import logging
import uuid

from hybridization_module.hybridization_functions.hmac import hmac_kdf
from hybridization_module.hybridization_functions.xorhmac import xorhmac_kdf
from hybridization_module.hybridization_functions.xoring import xoring_kdf
from hybridization_module.key_generation.key_source_factory import KeySourceFactory
from hybridization_module.key_generation.key_source_interface import KeySource
from hybridization_module.key_generation.key_source_threads import (
    KeySourceOperationHandler,
)
from hybridization_module.model.config import GeneralConfiguration, PeerInfo
from hybridization_module.model.exceptions import (
    KeyAlgorithmNotImplementedError,
    PeerNotConnectedError,
)
from hybridization_module.model.requests import (
    CloseRequest,
    GetKeyRequest,
    OpenConnectQos,
    OpenConnectRequest,
    OpenConnectUriParameters,
)
from hybridization_module.model.shared_enums import (
    ConnectionRole,
    HybridizationMethod,
    KeyExtractionAlgorithm,
    KeySourceOperation,
    PeerSessionType,
)
from hybridization_module.model.shared_types import NetworkAddress, PeerSessionReference
from hybridization_module.peer_connector.connector_interface import PeerConnectionManager

log = logging.getLogger(__name__)

class Etsi004Session:

    ### Initialization ###

    def __init__(
            self,
            node_config: GeneralConfiguration,
            peers_info: dict[str, PeerInfo],
            peer_manager: PeerConnectionManager,
            uri_params: OpenConnectUriParameters
        ) -> None:
        """
        Initialize the ETSI004 interface with QKD and PQC configurations.
        """

        ## Get the connection role

        if node_config.uuid == uri_params.source_uuid:
            connection_role = ConnectionRole.CLIENT
        elif node_config.uuid == uri_params.destination_uuid:
            connection_role = ConnectionRole.SERVER
        else:
            log.error("Neither %s nor %s match with the local uuid of %s", uri_params.source_uuid, uri_params.destination_uuid, node_config.uuid)
            raise ValueError("The open connect request did not contain the local node uuid")

        log.info("Chosed the connection role %s.", connection_role)

        ## Finding peer information (self.peer)

        peer_uuid = uri_params.destination_uuid if connection_role == ConnectionRole.CLIENT else uri_params.source_uuid

        if peer_uuid not in peers_info:
            log.error("The hybridization module with uuid %s is not registered.", peer_uuid)
            return {"status" : 1, "message" : f"The hybridization module with uuid {peer_uuid} is not registered."} #TODO I think since this is the __init__ method this will fail

        peer: PeerInfo = peers_info[peer_uuid]
        log.debug("Found the peer connection information %s.", peer)

        ## Get the key sources

        key_sources: dict[str, KeySource] = {}
        key_source_factory = KeySourceFactory(
            peer_info=peer,
            connection_role=connection_role,
            peer_manager=peer_manager,
            uri_params=uri_params,
            qkd_address=node_config.qkd_address
        )

        for key_algorithm in uri_params.key_algorithms:
            try:
                key_source = key_source_factory.build_key_source(key_algorithm)
            except KeyAlgorithmNotImplementedError:
                log.error("The algorithm %s is currently not supported.", key_algorithm)
                continue

            log.info("Adding the algorithm %s as the key_source %s", key_algorithm, key_source.get_id())
            key_sources[key_source.get_id()] = key_source

        if len(key_sources) == 0:
            raise ValueError("None of the provided algorithms are supported.")

        log.debug("Key sources initialized %s", key_sources)

        ## Initializing instance variables

        self.peer_manager: PeerConnectionManager = peer_manager
        self.role: ConnectionRole = connection_role
        self.peer: PeerInfo = peer

        self.session_id: str = ""
        self.qos: OpenConnectQos = None
        self.key_sources: dict[str, KeySource] = key_sources
        self.hybrid_method: HybridizationMethod = uri_params.hybrid_method
        self.key_algorithms: list[KeyExtractionAlgorithm] = uri_params.key_algorithms
        self.key_gen_requirements: collections.Counter[KeyExtractionAlgorithm] = uri_params.key_gen_requirements
        log.debug("Etsi004Session initialized.")


    ### General support methods ###

    def _do_results_meet_requirements(self, succesful_ids: list[int]) -> bool:

        succesful_algorithm = []
        for source_id in succesful_ids:
            succesful_algorithm.append(self.key_algorithms[source_id])

        return self.key_gen_requirements <= collections.Counter(succesful_algorithm)

    ### Open Connect ###

    def _share_ksid(self, connection_id: str, target: NetworkAddress) -> uuid.UUID:
        session_ref = PeerSessionReference(
            type=PeerSessionType.SHARE_KSID,
            id=connection_id
        )

        log.debug("Connecting peer %s to get the ksid of the session.", target)
        with self.peer_manager.connect_peer(session_ref, self.role, target) as sock:
            if self.role == ConnectionRole.CLIENT:
                ksid_bytes = uuid.uuid4().bytes
                log.debug("[CLIENT] Shared Hybrid KSID generated. Sending it to the server.")
                sock.sendall(ksid_bytes)
            elif self.role == ConnectionRole.SERVER:
                log.debug("[SEVER] Waiting for connection ksid.")
                ksid_bytes = sock.recv(16)
            else:
                raise ValueError(f"Invalid role. Must be {ConnectionRole.CLIENT} or {ConnectionRole.SERVER}.")

        return str(uuid.UUID(bytes=ksid_bytes))


    def open_connect(self, oc_request: OpenConnectRequest) -> dict:
        """
        Handles OPEN_CONNECT requests.
        Saves the key chunk size and hybrid method in the key stream state.

        Args:
            oc_request (OpenConnectRequest): The data of the OPEN_CONNECT request aimed to start this session.

        Returns:
            dict: Response with status and key_stream_id.
        """
        self.qos = oc_request.qos

        try:
            # Generate a key_stream_id of the hybrid session
            hybrid_ksid = self._share_ksid(oc_request.get_connection_id(), self.peer.address)
            log.info("Hybrid ksid generated with %s: %s", self.peer.address, hybrid_ksid)
        except (PeerNotConnectedError, TimeoutError, RuntimeError) as e:
            log.error("Failed to share ksid with %s: %s", self.peer.address, e)
            return {"status": 1, "message": str(e)}

        self.session_id = hybrid_ksid

        # Run the open_connect thread for all the key sources
        key_operation_handler = KeySourceOperationHandler()
        key_operation_handler.start_threads(
            self.session_id,
            list(self.key_sources.values()),
            KeySourceOperation.OPEN_CONNECT,
            (hybrid_ksid, self.qos))
        results = key_operation_handler.get_results()

        if not results:
            log.error("None of the sources could open connect, sending error response to agent.")
            return {"status": 1, "message": "None of the key sources could open connect."}

        if not self._do_results_meet_requirements(list(results.keys())):
            log.error("Failed to fetch enough keys to meet the following requirements %s.", dict(self.key_gen_requirements))
            return {"status": 1, "message": "Failed to fetch the required keys from the sources."}

        failed_key_sources_ids = []
        for key_source_id, key_source in self.key_sources.items():
            if key_source_id not in results:
                failed_key_sources_ids.append(key_source_id)

        for key_source_id in failed_key_sources_ids:
            log.warning("The source %s failed to open connect, removing it from available key sources for future operations.", key_source_id)
            self.key_sources.pop(key_source_id)

        # Respond with the key_stream_id
        return {"status": 0, "key_stream_id": hybrid_ksid}

    ### Get Key ###

    def get_key(self, gk_request: GetKeyRequest) -> dict:
        """
        Handles GET_KEY requests.
        Retrieves keys from sources and hybridizes them.

        Args:
            request_gk (GetKeyRequest): The data of a GET_KEY request aimed to this session.

        Returns:
            dict: Response with status and key buffer.
        """

        # Run the get_key thread for all the key sources
        key_operation_handler = KeySourceOperationHandler()
        key_operation_handler.start_threads(self.session_id, list(self.key_sources.values()), KeySourceOperation.GET_KEY, ())
        results = key_operation_handler.get_results()

        # If no keys were fetched, return an error
        if not results:
            log.error("Failed to fetch any keys from sources. Aborting operation")
            return {"status": 1, "message": "Failed to fetch any keys from sources"}

        if not self._do_results_meet_requirements(list(results.keys())):
            log.error("Failed to fetch enough keys to meet the following requirements %s.", dict(self.key_gen_requirements))
            return {"status": 1, "message": "Failed to fetch the required keys from the sources."}

        log.debug("Fetched key dict: %s", results)
        keys = list(results.values())

        # There cannot be hybridization if there was only one key
        if len(keys) < 2:
            key_buffer = list(keys[0])

            if len(key_buffer) > self.qos.key_chunk_size:
                key_buffer = key_buffer[:self.qos.key_chunk_size]

            log.info("Only one key was generated, no hibridization is required.")
            log.debug("Hybrid Key: %s", key_buffer)
            return {"status": 0, "key_buffer": key_buffer}

        if not all(isinstance(key, bytes) for key in keys):
            raise TypeError("All keys must be bytes.")

        log.info("Key generation completed, starting key hybridization proccess using %s.", self.hybrid_method)

        keys.sort() # We do this to ensure the order of the keys is the same in both modules.

        if self.hybrid_method == HybridizationMethod.XOR:
            hybrid_key = xoring_kdf(keys, self.qos.key_chunk_size)
        elif self.hybrid_method == HybridizationMethod.HMAC:
            hybrid_key = hmac_kdf(keys)
        elif self.hybrid_method == HybridizationMethod.XORHMAC:
            hybrid_key = xorhmac_kdf(keys, self.qos.key_chunk_size)
        else:
            return {"status": 1, "message": "Unknown hybrid method"}

        # Truncate the hybrid key to the specified chunk_size
        if len(hybrid_key) > self.qos.key_chunk_size:
            hybrid_key = hybrid_key[:self.qos.key_chunk_size]

        # Respond with the hybrid key
        log.info("Keys successfully hybridazed using %s.", self.hybrid_method)
        log.debug("Hybrid Key: %s", list(hybrid_key))

        return {"status": 0, "key_buffer": list(hybrid_key)}

    ### Close ###

    def close(self, cl_request: CloseRequest) -> dict:
        """
        Handles CLOSE requests.
        Removes the key_stream_id from memory.

        Args:
            cl_request (CloseRequest): The data of a CLOSE request aimed to this session.

        Returns:
            dict: Response with status.
        """

        # Run the close thread for all the key sources
        key_operation_handler = KeySourceOperationHandler()
        key_operation_handler.start_threads(self.session_id, list(self.key_sources.values()), KeySourceOperation.CLOSE, ())
        key_operation_handler.get_results()

        return {"status" : 0}