"""Driving rules: who may drive, which commands are valid and when the robot must stop.

This module knows nothing about YARP or Tornado, so the rules can be tested alone.
"""
import math
import time

DRIVE_TIMEOUT = 0.3     # seconds without a drive command before the base is stopped
IDLE_TAKEOVER = 60.0    # seconds of inactivity after which another user can take control
STOP_REPEAT = 0.1       # delay of the second zero velocity sent by an emergency stop
MAX_PIXEL = 10000


class CommandError(ValueError):
    """The client sent a command that is not valid or not allowed."""


def _number(message, key, low, high):
    value = message.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise CommandError("'{0}' must be a number".format(key))
    if not low <= value <= high:
        raise CommandError("'{0}' must be between {1} and {2}".format(key, low, high))
    return int(value)


class ControlHub(object):
    """Shared by all the control connections.

    `output` provides send_base(left, right, forward), send_camera(points),
    send_map(points) and send_head(points). A session is any object with a `user`
    attribute and a notify(state) method.
    """

    def __init__(self, output, clock=time.monotonic):
        self._output = output
        self._clock = clock
        self._sessions = set()
        self._driver = None
        self._moving = False
        self._lastDrive = 0.0
        self._lastActivity = 0.0
        self._repeatStopAt = None

    # ---- sessions ----

    def join(self, session):
        self._sessions.add(session)
        if self._driver is None:
            self._setDriver(session)
        else:
            session.notify(self._stateFor(session))

    def leave(self, session):
        self._sessions.discard(session)
        if session is self._driver:
            self._setDriver(None)

    def isDriver(self, session):
        return session is not None and session is self._driver

    def isDriverUser(self, user):
        return self._driver is not None and self._driver.user == user

    def _setDriver(self, session):
        try:
            self._stopBase()
        finally:
            self._driver = session
            self._lastActivity = self._clock()
            for other in list(self._sessions):
                other.notify(self._stateFor(other))

    def _stateFor(self, session):
        return {"type": "state",
                "driving": session is self._driver,
                "driver": self._driver.user if self._driver is not None else None}

    def _takeControl(self, session):
        driver = self._driver
        if driver is session:
            return
        idle = self._clock() - self._lastActivity
        if driver is not None and driver.user != session.user and idle < IDLE_TAKEOVER:
            raise CommandError("{0} is driving".format(driver.user))
        self._setDriver(session)

    # ---- commands ----

    def handle(self, session, message):
        if not isinstance(message, dict):
            raise CommandError("The command must be a JSON object")
        kind = message.get("type")

        # Stopping the robot is always allowed, even to who is only watching
        if kind == "stop":
            self.emergencyStop()
            return
        if kind == "take_control":
            self._takeControl(session)
            return

        if kind not in ("drive", "pointer", "release_control"):
            raise CommandError("Unknown command")
        if not self.isDriver(session):
            raise CommandError("You are not driving")
        self._lastActivity = self._clock()

        if kind == "drive":
            self._drive(message)
        elif kind == "pointer":
            self._pointer(message)
        else:
            self._setDriver(None)

    def _drive(self, message):
        left = _number(message, "left", 0, 100)
        right = _number(message, "right", 0, 100)
        forward = _number(message, "forward", 0, 100)
        if left and right:
            raise CommandError("Cannot turn left and right together")
        if not (left or right or forward):
            self._stopBase()
            return
        # Set before sending: if the write fails the watchdog still tries to stop
        self._moving = True
        self._lastDrive = self._clock()
        self._output.send_base(left, right, forward)

    def _pointer(self, message):
        target = message.get("target")
        button = message.get("button")
        keys = ("x", "y", "x_end", "y_end") if "x_end" in message else ("x", "y")
        points = [_number(message, key, 0, MAX_PIXEL) for key in keys]
        senders = {("camera", "left"): self._output.send_camera,
                   ("camera", "right"): self._output.send_head,
                   ("map", "left"): self._output.send_map}
        try:
            send = senders[(target, button)]
        except (KeyError, TypeError):
            raise CommandError("Unknown pointer target or button")
        self._stopBase()
        send(points)

    # ---- stopping ----

    def _stopBase(self):
        """Zero the velocity, only if this hub was driving: while the robot is
        navigating, freeFloorViewer takes any message as a request to cancel."""
        if self._moving:
            self._output.send_base(0, 0, 0)
            self._moving = False

    def emergencyStop(self):
        """Cancel the navigation and zero the velocity. While the robot is navigating the
        first message only cancels the navigation, so a second one follows."""
        self._repeatStopAt = self._clock() + STOP_REPEAT
        self._output.send_base(0, 0, 0)
        self._moving = False

    def shutdown(self):
        self._stopBase()

    def checkTimeout(self):
        """To be called often. Stops the base when the drive commands stop arriving."""
        if self._repeatStopAt is not None and self._clock() >= self._repeatStopAt:
            self._repeatStopAt = None
            self._output.send_base(0, 0, 0)
        if self._moving and self._clock() - self._lastDrive > DRIVE_TIMEOUT:
            self._stopBase()
