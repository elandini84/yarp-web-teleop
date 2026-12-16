from .BaseLogHandler import *

class RegisterHandler(BaseLogHandler):

    def initialize(self, absPath, aur, myPage="/static/html/register.html", my_db=None,adminkey=None):
        BaseLogHandler.initialize(self, absPath, aur, myPage, my_db)
        self._adminKey = "" if adminkey is None else adminkey

    def _show(self, userName="", error=""):
        self.render(self.absPath, userName=userName, error=error, logged=bool(self.current_user))

    def get(self):
        self._show()

    def post(self):
        name = self.get_body_argument("name", "")
        password = self.get_body_argument("password", "", strip=False)
        if not name or not password:
            self._show(name, "Choose a user name and a password.")
        elif self._adminKey and self.get_body_argument("admin_key", "", strip=False) != self._adminKey:
            self._show(name, "Wrong admin key. Ask who manages the robot.")
        elif self.checkUser(name):
            self._show(name, "This user name is already taken. Choose another one.")
        else:
            self.my_db.execute("INSERT INTO users (name, password) VALUES (?,?)", (name, password))
            self.my_db.commit()
            self.redirect("/" if self.current_user else "/login?registered=1")
