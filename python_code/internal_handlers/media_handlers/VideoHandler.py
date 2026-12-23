import json
from tornado.web import HTTPError
from tornado.websocket import WebSocketClosedError

from python_code.internal_handlers.credential_handlers.AuthenticatedSocket import AuthenticatedSocket

MAX_IN_FLIGHT = 2


class VideoHandler(AuthenticatedSocket):
    """Sends the frames of a stream. The page confirms every frame it has shown: when it
    falls behind the old frames are skipped, so that the delay does not grow."""

    def initialize(self, relays):
        self._relays = relays
        self._relay = None
        self._inFlight = 0
        self._waiting = None

    def prepare(self):
        super().prepare()
        if self.path_args[0] not in self._relays:
            raise HTTPError(404)

    def open(self, name):
        self.set_nodelay(True)
        self._relay = self._relays[name]
        self._relay.add(self)

    def on_message(self, message):
        self._inFlight = max(0, self._inFlight - 1)
        if self._waiting is not None:
            frame, self._waiting = self._waiting, None
            self.sendFrame(frame)

    def on_close(self):
        if self._relay is not None:
            self._relay.remove(self)

    def sendFrame(self, frame):
        if self._inFlight >= MAX_IN_FLIGHT:
            self._waiting = frame
            return
        self._inFlight += 1
        self._write(frame, binary=True)

    def sendStatus(self, live):
        self._write(json.dumps({"live": live}))

    def _write(self, *args, **kwargs):
        try:
            self.write_message(*args, **kwargs)
        except WebSocketClosedError:
            pass
