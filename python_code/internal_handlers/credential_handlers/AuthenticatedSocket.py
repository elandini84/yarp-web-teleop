from tornado.web import HTTPError
from tornado.websocket import WebSocketHandler

from .CurrentUser import CurrentUser


class AuthenticatedSocket(CurrentUser, WebSocketHandler):
    """A WebSocket that only accepts logged in users."""

    def prepare(self):
        if not self.current_user:
            raise HTTPError(401)

    @property
    def user(self):
        return self.current_user
