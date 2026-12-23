import asyncio
import hmac
from concurrent.futures import ThreadPoolExecutor

from tornado.ioloop import IOLoop
from tornado.web import RequestHandler

from python_code.accounts import AccountError
from .CurrentUser import CurrentUser

WRONG_LOGIN_DELAY = 1.0
# One at a time: many login attempts must not slow down the driving
_hashing = ThreadPoolExecutor(max_workers=1)


def runHashing(function, *args):
    return IOLoop.current().run_in_executor(_hashing, function, *args)


class AccountHandler(CurrentUser, RequestHandler):

    @property
    def users(self):
        return self.settings["users"]


class AuthHandler(AccountHandler):
    """Used by the page, and by a proxy, to know if the login is still valid."""

    def get(self):
        self.set_status(200 if self.current_user else 401)


class LoginHandler(AccountHandler):

    def _show(self, userName="", error=""):
        self.render("login.html", userName=userName, error=error,
                    registered=bool(self.get_query_argument("registered", "")))

    def get(self):
        if self.current_user:
            self.redirect("/")
            return
        self._show()

    async def post(self):
        name = self.get_body_argument("name", "")
        password = self.get_body_argument("password", "", strip=False)
        if not await self.users.check(name, password, runHashing):
            await asyncio.sleep(WRONG_LOGIN_DELAY)
            self._show(name, "Wrong user name or password.")
            return
        self.set_secure_cookie("user", name, expires_days=7, httponly=True, samesite="Lax",
                               secure=self.request.protocol == "https")
        self.redirect("/")


class LogoutHandler(AccountHandler):

    def post(self):
        self.clear_cookie("user")
        self.redirect("/login")


class RegisterHandler(AccountHandler):

    def initialize(self, adminKey):
        self._adminKey = adminKey

    def _show(self, userName="", error=""):
        self.render("register.html", userName=userName, error=error, logged=bool(self.current_user))

    def get(self):
        self._show()

    async def post(self):
        name = self.get_body_argument("name", "")
        key = self.get_body_argument("admin_key", "")
        if not hmac.compare_digest(key.encode(), self._adminKey.encode()):
            await asyncio.sleep(WRONG_LOGIN_DELAY)
            self._show(name, "Wrong admin key. Ask who manages the robot.")
            return
        try:
            await self.users.add(name, self.get_body_argument("password", "", strip=False), runHashing)
        except AccountError as e:
            self._show(name, str(e))
            return
        self.redirect("/" if self.current_user else "/login?registered=1")
