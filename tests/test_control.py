import unittest

from python_code.control import CommandError, ControlHub, DRIVE_TIMEOUT, IDLE_TAKEOVER, STOP_REPEAT


class Output(object):
    def __init__(self):
        self.sent = []

    def send_base(self, *values):
        self.sent.append(("base",) + values)

    def send_camera(self, points):
        self.sent.append(("camera", points))

    def send_map(self, points):
        self.sent.append(("map", points))

    def send_head(self, points):
        self.sent.append(("head", points))


class Session(object):
    def __init__(self, user):
        self.user = user
        self.states = []

    def notify(self, state):
        self.states.append(state)


ZERO = ("base", 0, 0, 0)
LEFT = {"type": "drive", "left": 50, "right": 0, "forward": 0}


class ControlHubTest(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.out = Output()
        self.hub = ControlHub(self.out, clock=lambda: self.now)
        self.anna, self.bob = Session("anna"), Session("bob")
        self.hub.join(self.anna)
        self.hub.join(self.bob)

    def test_first_user_drives_and_the_others_watch(self):
        self.assertTrue(self.anna.states[-1]["driving"])
        self.assertEqual(self.bob.states[-1], {"type": "state", "driving": False, "driver": "anna"})
        with self.assertRaises(CommandError):
            self.hub.handle(self.bob, LEFT)
        self.assertEqual(self.out.sent, [])

    def test_stops_when_commands_stop_arriving(self):
        self.hub.handle(self.anna, LEFT)
        self.now += DRIVE_TIMEOUT / 2
        self.hub.checkTimeout()
        self.assertEqual(self.out.sent, [("base", 50, 0, 0)])
        self.now += DRIVE_TIMEOUT
        self.hub.checkTimeout()
        self.hub.checkTimeout()
        self.assertEqual(self.out.sent, [("base", 50, 0, 0), ZERO])

    def test_release_stops_once(self):
        self.hub.handle(self.anna, LEFT)
        release = {"type": "drive", "left": 0, "right": 0, "forward": 0}
        self.hub.handle(self.anna, release)
        self.hub.handle(self.anna, release)
        self.assertEqual(self.out.sent[1:], [ZERO])

    def test_disconnection_stops_the_robot_and_frees_the_control(self):
        self.hub.handle(self.anna, LEFT)
        self.hub.leave(self.anna)
        self.assertEqual(self.out.sent[-1], ZERO)
        self.assertIsNone(self.bob.states[-1]["driver"])
        self.hub.handle(self.bob, {"type": "take_control"})
        self.assertTrue(self.hub.isDriver(self.bob))

    def test_leaving_while_not_driving_does_not_cancel_the_navigation(self):
        self.hub.handle(self.anna, {"type": "pointer", "target": "map", "button": "left", "x": 1, "y": 2})
        self.hub.leave(self.anna)
        self.now += 10
        self.hub.checkTimeout()
        self.assertEqual(self.out.sent, [("map", [1, 2])])

    def test_takeover_only_when_idle(self):
        with self.assertRaises(CommandError):
            self.hub.handle(self.bob, {"type": "take_control"})
        self.now += IDLE_TAKEOVER
        self.hub.handle(self.bob, {"type": "take_control"})
        self.assertFalse(self.anna.states[-1]["driving"])
        self.assertTrue(self.hub.isDriver(self.bob))

    def test_same_user_can_take_over_at_once(self):
        tab = Session("anna")
        self.hub.join(tab)
        self.hub.handle(tab, {"type": "take_control"})
        self.assertTrue(self.hub.isDriver(tab))

    def test_anybody_can_stop_and_the_stop_is_repeated(self):
        self.hub.handle(self.bob, {"type": "stop"})
        self.assertEqual(self.out.sent, [ZERO])
        self.now += STOP_REPEAT
        self.hub.checkTimeout()
        self.hub.checkTimeout()
        self.assertEqual(self.out.sent, [ZERO, ZERO])

    def test_pointer_messages(self):
        for target, button, sent in (("camera", "left", "camera"), ("camera", "right", "head"), ("map", "left", "map")):
            message = {"type": "pointer", "target": target, "button": button, "x": 1, "y": 2}
            self.hub.handle(self.anna, message)
            self.hub.handle(self.anna, dict(message, x_end=3, y_end=4))
            self.assertEqual(self.out.sent[-2:], [(sent, [1, 2]), (sent, [1, 2, 3, 4])])

    def test_wrong_messages_are_refused(self):
        pointer = {"type": "pointer", "target": "map", "button": "left", "x": 1, "y": 2}
        for message in ([], None, {}, {"type": []}, {"type": "drive"}, dict(LEFT, left=101), dict(LEFT, left=-1),
                        dict(LEFT, left=float("nan")), dict(LEFT, left=True), dict(LEFT, left="50"),
                        dict(LEFT, right=50), dict(pointer, x=-1), dict(pointer, button="right"),
                        dict(pointer, target=[]), dict(pointer, x_end=3)):
            with self.assertRaises(CommandError, msg=repr(message)):
                self.hub.handle(self.anna, message)
        self.assertEqual(self.out.sent, [])


if __name__ == "__main__":
    unittest.main()
