from .BaseLogHandler import *


class LoginHandler(BaseLogHandler):

    def initialize(self, absPath, aur, myPage="/static/html/login.html", my_db=None):
        BaseLogHandler.initialize(self, absPath, aur, myPage, my_db)

    def _show(self, userName="", error=""):
        self.render(self.absPath, userName=userName, error=error,
                    registered=bool(self.get_query_argument("registered", "")))

    def get(self):
        if self.current_user:
            self.redirect("/")
            return
        self._show()

    def post(self):
        name = self.get_body_argument("name", "")
        password = self.get_body_argument("password", "", strip=False)
        dbCheck = self.checkPassword(name, password)
        if dbCheck == UNKNOWN_USER:
            self._show(name, "There is no user with this name. Check it, or register first.")
        elif dbCheck == WRONG_PWD:
            self._show(name, "Wrong password. Try again.")
        elif self._aur.addUser(name) == ALREADY_LOGGED:
            self._show(name, "This user is already logged in somewhere else. Log out there first.")
        else:
            self.set_secure_cookie("user", name, httponly=True)
            self.redirect("/")
