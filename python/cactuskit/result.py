"""What a function returns: a payload, or a payload with a status."""

import inspect
import json
import sys
import time as tm
from enum import IntEnum
from typing import Union

from .web import Response, events

DELIMITER = ";"
SIZE_TYPE = int
PAYLOAD_TYPE = Union[dict, list, str, int, float, bool, None]
PAYLOAD_TYPES = (dict, list, str, int, float, bool, type(None))

# HTTP Status
class HttpStatus(IntEnum):
    HTTP_OK = 200
    HTTP_NOT_FOUND = 404

    @classmethod
    def HTTP_CUSTOM(cls, code: int) -> "HttpStatus":
        return cls(code)

    @classmethod
    def _missing_(cls, value: int) -> "HttpStatus":
        obj = int.__new__(cls, value)
        obj._name_ = f"HTTP_CUSTOM_{value}"
        obj._value_ = value
        return obj

# Response Object
class CactusResponse:
    def __init__(self, payload: PAYLOAD_TYPE, status_code: HttpStatus):
        self._payload = payload
        self._status_code = status_code
        self._timestamp = tm.time()

    def __repr__(self) -> str:
        return DELIMITER.join([
            f"Status={self.get_status_code()}",
            f"PSize={self.get_payload_size()}b",
            f"PHash={self.get_payload_hash()}",
            f"Size={self.get_size()}b",
            f"Time={self.get_timestamp():.3f}"
        ])

    def get_payload(self) -> PAYLOAD_TYPE:
        return self._payload

    def get_payload_size(self) -> SIZE_TYPE:
        return sys.getsizeof(self._payload)

    def get_size(self) -> SIZE_TYPE:
        return sys.getsizeof(self)

    def get_payload_hash(self) -> int:
        # Payloads may nest lists and dicts, which have no hash of their own.
        return hash(json.dumps(self._payload, sort_keys=True, default=str))

    def get_status_code(self) -> HttpStatus:
        return self._status_code

    def get_timestamp(self) -> float:
        return self._timestamp
    
class CactusEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, CactusResponse):
            return o.__dict__
        return super().default(o)


def make_res(payload: PAYLOAD_TYPE,
             status_code: HttpStatus = HttpStatus.HTTP_OK) -> CactusResponse:
    return CactusResponse(payload, status_code)


def unauthorized() -> CactusResponse:
    return make_res({"error": "authentication required"}, HttpStatus.HTTP_CUSTOM(401))


def to_response(result):
    """What a function returned, as a response object."""
    if isinstance(result, (Response, CactusResponse)):
        return result
    if inspect.isgenerator(result) or inspect.isasyncgen(result):
        return events(result)
    if isinstance(result, tuple) and len(result) == 2 and isinstance(result[0], HttpStatus):
        return make_res(result[1], status_code=result[0])
    if isinstance(result, tuple):
        result = list(result)
    if isinstance(result, PAYLOAD_TYPES):
        return make_res(result)
    raise TypeError(f"a function returns JSON values or a Response, not {type(result).__name__}")
