from tornado.web import HTTPError
from tornado.websocket import WebSocketHandler


class AuthenticatedSocket(WebSocketHandler):
    """A WebSocket that only accepts logged in users."""

    def get_current_user(self):
        return self.get_secure_cookie("user")

    def prepare(self):
        if not self.current_user:
            raise HTTPError(401)

    @property
    def user(self):
        return self.current_user.decode()
