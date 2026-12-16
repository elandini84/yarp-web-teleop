from tornado.web import RequestHandler

from python_code.internal_handlers.credential_handlers.CurrentUser import CurrentUser


class IndexHandler(CurrentUser, RequestHandler):

    def initialize(self, audioBufferLen):
        self._audioBufferLen = audioBufferLen

    def get(self):
        if not self.current_user:
            self.redirect("/login")
            return
        self.render("index.html", user=self.current_user, audioBufferLen=self._audioBufferLen)
