import logging
import threading
import time
from typing import Callable

from hybridization_module.key_generation.key_source_interface import KeySource
from hybridization_module.model.requests import OpenConnectQos
from hybridization_module.model.shared_enums import KeySourceOperation

log = logging.getLogger(__name__)

### Key source handlers ###

def _handle_open_connect_thread(
    source: KeySource,
    session_id: str,
    results_dict: dict[str, bool],
    results_lock: threading.Lock,
    hybrid_ksid: str,
    qos: OpenConnectQos,
) -> None:

    start_time = time.perf_counter()
    source_id = source.get_id()
    try:
        log.info("Attempting to OPEN CONNECT source %s of session %s...", source_id, session_id)
        source.open_connect(hybrid_ksid, qos)
        log.info("OPEN CONNECT succesful at source %s of session %s.", source_id, session_id)

        with results_lock:
            results_dict[source_id] = True

        time_elapsed = (time.perf_counter()-start_time)*1000
        log.info("OPEN CONNECT for source %s took %s ms", source_id, time_elapsed)

    except Exception as e:
        log.error("Failed OPEN CONNECT source %s of session %s: %s", source_id, session_id, e)

def _handle_get_key_thread(source: KeySource, session_id: str, results_dict: dict[str, bytes], results_lock: threading.Lock) -> None:

    start_time = time.perf_counter()
    source_id = source.get_id()
    try:
        log.info("Attempting to GET KEY from source %s of session %s...", source_id, session_id)
        result = source.get_key()
        log.info("Obtained key from source %s of session %s.", source_id, session_id)

        if not isinstance(result, bytes):
            raise TypeError("The source returned %s instead of bytes", type(result))

        with results_lock:
            results_dict[source_id] = result

        time_elapsed = (time.perf_counter()-start_time)*1000
        log.info("GET KEY for source %s took %s ms", source_id, time_elapsed)

    except Exception as e:
        log.error("Failed GET KEY from source %s of session %s: %s", source_id, session_id, e)

def _handle_close_thread(source: KeySource, session_id: str, results_dict: dict[str, bytes], results_lock: threading.Lock) -> None:

    start_time = time.perf_counter()
    source_id = source.get_id()
    try:
        log.info("Attempting to CLOSE source %s of session %s...", source_id, session_id)
        source.close()
        log.info("Source %s of session %s closed.", source_id, session_id)

        time_elapsed = (time.perf_counter()-start_time)*1000
        log.info("CLOSE for source %s took %s ms", source_id, time_elapsed)

    except Exception as e:
        log.error("Failed to CLOSE source %s of session %s: %s", source_id, session_id, e)

### Thread management ###

class KeySourceOperationHandler():

    _KEY_OPERATION_HANDLERS: dict[KeySourceOperation, Callable] = {
        KeySourceOperation.OPEN_CONNECT : _handle_open_connect_thread,
        KeySourceOperation.GET_KEY : _handle_get_key_thread,
        KeySourceOperation.CLOSE : _handle_close_thread
    }

    def __init__(self) -> None:
        self._threads: list[threading.Thread] = []
        self._results: dict[str, bytes] = {}
        self._results_lock = threading.Lock()


    def start_threads(
        self,
        session_id: str,
        key_sources: list[KeySource],
        operation: KeySourceOperation,
        additional_args: tuple
    ) -> None:

        thread_operation = self._KEY_OPERATION_HANDLERS[operation]

        for source in key_sources:
            key_source_id = source.get_id()
            thread_name = f"{source.get_key_type()}-{session_id[:6]}-{key_source_id}"
            args = [source, session_id, self._results, self._results_lock]
            args.extend(additional_args)
            thread = threading.Thread(target=thread_operation, args=args, name=thread_name)

            log.debug("Starting %s thread for %s", operation, key_source_id)
            thread.start()
            self._threads.append(thread)

    def get_results(self, timeout: int = 10) -> dict[str, bytes]:

        for t in self._threads:
            t.join(timeout=timeout)
            if t.is_alive():
                log.warning("Thread %s exceeded timeout and is still running.", t.name)

        return self._results
