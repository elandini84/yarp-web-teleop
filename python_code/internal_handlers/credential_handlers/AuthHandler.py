from tornado.web import RequestHandler


class AuthHandler(RequestHandler):

    def get(self):
        if not self.current_user:
            self.set_status(401, "User not logged in")
        self.finish()

    def get_current_user(self):
        return self.get_secure_cookie("user")
