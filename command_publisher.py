from __future__ import annotations

import json
import os

import zmq

DEFAULT_ENDPOINT = "tcp://*:5555"


class CommandPublisher:
    """Publishes traction commands as JSON over a ZeroMQ PUB socket.

    This process binds the endpoint; the manual-control process connects with a
    SUB socket (subscribed to everything) and receives one JSON message per command.
    """

    def __init__(self, endpoint: str | None = None):
        self.endpoint = endpoint or os.environ.get("TRACTION_ZMQ_ENDPOINT", DEFAULT_ENDPOINT)
        self._context = zmq.Context.instance()
        self._socket = self._context.socket(zmq.PUB)
        self._socket.setsockopt(zmq.LINGER, 200)
        self._socket.setsockopt(zmq.SNDHWM, 100)
        self._socket.bind(self.endpoint)

    def send(self, payload: dict) -> None:
        try:
            self._socket.send_string(json.dumps(payload), flags=zmq.NOBLOCK)
        except zmq.Again:
            pass  # slow/absent subscriber; drop rather than block the UI

    def close(self) -> None:
        self._socket.close()
