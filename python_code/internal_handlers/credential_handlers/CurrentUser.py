class CurrentUser(object):
    """For the handlers: who is logged in. A deleted user is out immediately."""

    def get_current_user(self):
        cookie = self.get_secure_cookie("user", max_age_days=7)
        name = cookie.decode() if cookie else None
        return name if name and self.settings["users"].exists(name) else None
