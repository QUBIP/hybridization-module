#kdfix/key/qkd_source.py

import json
import logging
import socket
import time

from hybridization_module.key_generation.key_source_interface import KeySource
from hybridization_module.model.exceptions import QkdError, check_status
from hybridization_module.model.requests import (
    OpenConnectQos,
    OpenConnectRequest,
    OpenConnectUriParameters,
)
from hybridization_module.model.shared_enums import Etsi004V2_1Status, KeyType
from hybridization_module.model.shared_types import NetworkAddress
from hybridization_module.utils.key_formatting import key_to_bytes

log = logging.getLogger(__name__)

class QKDSource(KeySource):
    def __init__(self,
        source_id: int,
        uri_params: OpenConnectUriParameters,
        qkd_node_address: NetworkAddress,
    ) -> None:
        """Initialize the QKD source preparing everything to send ETSI QKD 004 requests to the key provider.

        Args:
            source_id (int): The number that identifies the the source in the session.
            uri_params (OpenConnectUriParameters): The parameters extracted from the uris of the open connect
            qkd_node_address (NetworkAddress): The network address of the sever that will provide qkd key.
        """
        self.id: int = source_id
        log.debug("Initializing QKD source with id: %s", self.id)

        self.qkd_node_address: NetworkAddress = qkd_node_address
        self.qkd_ksid: str = ""
        self.get_key_index: int = 0

        self.source_node = uri_params.source_uuid
        self.destination_node = uri_params.destination_uuid

        log.debug("Configuration loaded:")
        log.debug("node_address=%s", self.qkd_node_address)

    @classmethod
    def get_key_type(cls) -> KeyType:
        return KeyType.QKD

    def get_id(self) -> int:
        return self.id

    ### Supporting methods ###

    def _send_request_to_kms(self, request: dict, timeout: int = 10) -> dict:
        """
        Sends the request to the QKD Key management system,
        waits for its reponse and returns it in JSON format.

        Args:
            request (dict): A ETSI QKD 004 request in dictionary that can be parsed dto JSON.
            timeout (int, optional): The connection timeout. Defaults to 10.

        Returns:
            dict: The JSON that was received as response to the request.
        """

        # Connect to the KMS socket
        kms_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        kms_socket.settimeout(timeout)

        try:
            kms_socket.connect(self.qkd_node_address.to_tuple())
            log.debug("Connected with QKD socket.")
        except Exception as e:
            log.error("Error with connection to QKD socket: %s", e)
            raise QkdError("Unable to establish connection to the KMS node.") from e

        # Send request and receive response
        with kms_socket:
            kms_socket.sendall(json.dumps(request).encode("utf8"))
            response = kms_socket.recv(65057)
            log.debug("Received the following data from KMS %s", response)

        # Analyse the reponse
        if not response:
            log.error("Received empty response from QKD stack.")
            raise QkdError("Received empty response from QKD stack.")

        try:
            response_data = json.loads(response.decode("utf8"))
        except json.JSONDecodeError as e:
            log.error("Failed to decode JSON response from QKD stack: %s", e)
            raise QkdError("Failed to decode JSON response") from e

        return response_data

    ### Open Connect ###

    def open_connect(self, hybrid_ksid: str, qos: OpenConnectQos, timeout: int = 10) -> None:
        """Implements the open_connect() method from KeySource (See parameter documentation there)

        Sends an ETSI QKD 004 OPEN_CONNECT request operation to the QKD key provider so it can
        start extracting key for the QKD source.

        Raises:
            QkdError: If the key extraction process could not start successfully.
        """

        # Prepare the OPEN_CONNECT request
        qkd_request = OpenConnectRequest(
            source=f"qkd://{hybrid_ksid}_1@{self.source_node}",
            destination=f"qkd://{hybrid_ksid}_2@{self.destination_node}",
            qos=qos.model_copy(deep=True)
        )

        open_connect_request = {
            "command": "OPEN_CONNECT",
            "data": qkd_request.model_dump()
        }
        log.debug("Built OPEN CONNECT Request for QKD stack: %s", open_connect_request)

        # Send the request and receive the response
        response = self._send_request_to_kms(open_connect_request, timeout)
        log.info("Received OPEN CONNECT response from QKD stack: %s", response)

        # Check the status in the response
        status = Etsi004V2_1Status(response.get("status", -1))
        if status != Etsi004V2_1Status.SUCCESSFUL:
            # Handle the error based on the status code
            check_status(status)

        # Extract the key_stream_id from the response
        self.qkd_ksid = response.get("key_stream_id", None)
        if not self.qkd_ksid:
            log.error("The response does not have a key_stream_id that identifies the connection.")
            raise QkdError("ERROR in the OPEN_CONNECT response: No key_stream_id found")

        log.debug("OPEN CONNECT completed. Obtained qkd ksid: %s", self.qkd_ksid)

    ### Get Key ###

    def get_key(self, retries: int = 5, timeout: int = 10) -> bytes:
        """Implements the get_key() method from KeySource (See parameter documentation there)

        Sends an ETSI QKD 004 GET_KEY request operation to the QKD key provider and returns the key
        received as a response.

        Raises:
            QkdError: If it is not possible to obtain key in the given timeout.
        """
        starting_time = time.time()

        response = {}
        status: Etsi004V2_1Status = Etsi004V2_1Status.UNKNOWN_ERROR
        repeatable_statuses = [Etsi004V2_1Status.GK_INSUFFICIENT_KEY, Etsi004V2_1Status.GK_PEER_APP_NOT_CONNECTED]

        # Prepare the GET_KEY request
        get_key_request = {
            "command": "GET_KEY",
            "data": {
                "key_stream_id": self.qkd_ksid,
                "index": self.get_key_index,
                "metadata": {
                    "size": 46,  # Adjust this size based on actual metadata requirements
                    "buffer": "The metadata field is not used for the moment."
                }
            }
        }

        # Ask the QKD key provider for key
        while time.time()-starting_time < timeout:
            response = self._send_request_to_kms(get_key_request, timeout)
            log.debug("Received the following GET_KEY response %s.", response)

            status = Etsi004V2_1Status(response.get("status", -1))
            log.debug("Received GET KEY response from QKD stack with status %s.", status.name)

            if status not in repeatable_statuses:
                break

            log.debug("Unable to get key but the status allows repeated operations. Repeating GET_KEY.")
            time.sleep(0.1)


        # Check if the operation was successful
        if status != Etsi004V2_1Status.SUCCESSFUL:
            # Handle the error based on the status code
            check_status(status)  # This will raise the corresponding exception

        # Extract the key buffer from the response
        key_buffer = response.get("key_buffer", None)
        if not key_buffer:
            log.error("The response does not have a key buffer from which key can be extracted.")
            raise QkdError("ERROR in the GET_KEY response: No key_buffer found")

        self.get_key_index += 1
        log.debug("GET KEY completed. Key Buffer: %s", key_buffer)
        return key_to_bytes(key_buffer)

    ### Close ###

    def close(self) -> None:
        """Implementes the close() method from KeySource

        Sends the ETSI QKD 004 Close operation to the QKD key provider
        so it stops generating keys for this source.

        Raises:
            QkdError: If there is any failure during the closing operation.
        """

        # Prepare the CLOSE request
        close_request = {
            "command": "CLOSE",
            "data": {
                "key_stream_id": self.qkd_ksid
            }
        }
        log.debug("Built CLOSE request for QKD Stack: %s", close_request)

        # Send the request and receive the response
        response = self._send_request_to_kms(close_request)
        log.debug("Received CLOSE response from QKD stack: %s", response)

        # Check the status in the response
        status = Etsi004V2_1Status(response.get("status", -1))
        if status != Etsi004V2_1Status.SUCCESSFUL:
            # Handle the error based on the status code
            check_status(status)  # This will raise the corresponding exception
        log.debug("CLOSE Completed for qkd KSID: %s", self.qkd_ksid)
