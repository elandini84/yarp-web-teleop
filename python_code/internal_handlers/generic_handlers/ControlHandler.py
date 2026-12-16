import json
from tornado.websocket import WebSocketClosedError

from python_code.control import CommandError
from python_code.internal_handlers.credential_handlers.AuthenticatedSocket import AuthenticatedSocket


class ControlHandler(AuthenticatedSocket):

    def initialize(self, hub):
        self._hub = hub

    def open(self):
        self.set_nodelay(True)
        self._hub.join(self)

    def on_close(self):
        self._hub.leave(self)

    def on_message(self, message):
        try:
            self._hub.handle(self, json.loads(message))
        except CommandError as e:
            self.notify({"type": "error", "message": str(e)})
        except ValueError:
            self.notify({"type": "error", "message": "The command is not valid JSON"})

    def notify(self, state):
        try:
            self.write_message(json.dumps(state))
        except WebSocketClosedError:
            pass
