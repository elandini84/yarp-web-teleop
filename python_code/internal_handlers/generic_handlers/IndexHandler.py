import os
from tornado.web import RequestHandler


class IndexHandler(RequestHandler):

    def initialize(self, absPath, audioBufferLen):
        self._page = os.path.join(absPath, "static", "html", "index.html")
        self._audioBufferLen = audioBufferLen

    def get_current_user(self):
        return self.get_secure_cookie("user")

    def get(self):
        if not self.current_user:
            self.redirect("/login")
            return
        self.render(self._page, user=self.current_user.decode(), audioBufferLen=self._audioBufferLen)
