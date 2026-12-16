from .BaseLogHandler import *

class LogoutHandler(BaseLogHandler):


    def post(self):
        if not self.current_user:
            self.redirect("/login")
            return
        if self._aur.removeUser(self.current_user.decode()) == LOGOUT_OK:
            self.clear_cookie("user")
            self.redirect("/login")
        else:
            self.render(self.absPath,user="{0}".format(self.current_user.decode()),error="The server has no open session for this user.")


    def initialize(self, absPath, aur, myPage="/static/html/logout.html", my_db=None):
        BaseLogHandler.initialize(self, absPath, aur, myPage, my_db)

    def get(self):
        if not self.current_user:
            self.redirect("/login")
            return
        self.render(self.absPath,user="{0}".format(self.current_user.decode()),error="")
