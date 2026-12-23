#!/usr/bin/env python3
"""The part of the fake robot (fakeRobot.xml) that a real robot computes from its sensors:

- the odometry, from the encoders of the two fake wheels moved by baseControl2,
  published on /fakeRobot/odometry:o for the localization (odomLocalizer);
- the frames that freeFloorViewer needs: map -> ground_link from the localization,
  ground_link -> depth_center from the joints of the fake head;
- the position of the robot for the fake laser, so that it sees the map from where the robot is.

Start it after the robot interface and baseControl2, and before the navigation (fakeNavigation.xml),
which connects to its odometry port when it starts."""
import math
import signal
import sys
import time

import numpy as np
import yarp

PERIOD = 0.05               # s
WHEELS = "/fakeRobot/mobile_base"
HEAD = "/fakeRobot/head"
ODOMETRY_OUT = "/fakeRobot/odometry:o"
LOCALIZATION_IN = "/fakeRobotState/localization:i"
LOCALIZATION_OUT = "/localization2D_nws_yarp/streaming:o"
LASER_LOCATION_OUT = "/fakeRobotState/laserLocation:o"
LASER_LOCATION_IN = "/fakeRobot/laser/location:i"

WHEEL_RADIUS = 0.16416      # m, as geom_r in baseControl2.ini
WHEEL_DISTANCE = 0.338      # m, as geom_L in baseControl2.ini

# The fake camera sees a wall 1.5 m in front of it. Tilted this way, the wall crosses the floor in the middle
# of the image, and freeFloorViewer marks a band there as free floor. Looking up, the band disappears.
CAMERA_HEIGHT = 1.53        # m
CAMERA_TILT = 80.0          # degrees down, with the head at zero. Head pitch adds to it, head yaw turns it left


def odometry_bottle(bottle, pose, speed):
    """Fill a Bottle with the fields of yarp::dev::Nav2D::Odometry, in the order of their wire format."""
    x, y, theta = pose
    forward, turn = speed
    c, s = math.cos(math.radians(theta)), math.sin(math.radians(theta))
    bottle.clear()
    for value in (x, y, theta, forward, 0.0, turn, forward * c, forward * s, turn):
        bottle.addFloat64(value)


def matrix(pose):
    result = yarp.Matrix(4, 4)
    for row in range(4):
        for column in range(4):
            result.set(row, column, float(pose[row][column]))
    return result


def ground_in_map(x, y, theta):
    pose = np.eye(4)
    c, s = math.cos(math.radians(theta)), math.sin(math.radians(theta))
    pose[:2, :2] = ((c, -s), (s, c))
    pose[:2, 3] = (x, y)
    return pose


def camera_in_ground(pitch, yaw):
    """The camera frame (x right, y down, z forward) in ground_link (x forward, y left, z up)."""
    level = np.array([[0, 0, 1], [-1, 0, 0], [0, -1, 0]], dtype=float)  # columns: camera x, y, z
    tilt, turn = math.radians(CAMERA_TILT + pitch), math.radians(yaw)
    down = np.array([[math.cos(tilt), 0, math.sin(tilt)], [0, 1, 0], [-math.sin(tilt), 0, math.cos(tilt)]])
    left = np.array([[math.cos(turn), -math.sin(turn), 0], [math.sin(turn), math.cos(turn), 0], [0, 0, 1]])
    pose = np.eye(4)
    pose[:3, :3] = left @ down @ level
    pose[:3, 3] = (0.0, 0.0, CAMERA_HEIGHT)
    return pose


class Odometry(object):
    """Differential drive: joint 0 is the left wheel, joint 1 the right one, in degrees."""

    def __init__(self):
        self.pose = [0.0, 0.0, 0.0]     # x, y in m, theta in degrees
        self.speed = (0.0, 0.0)         # m/s, degrees/s
        self._last = None

    def update(self, left, right, now):
        if self._last is not None:
            last_left, last_right, last_time = self._last
            step_left = math.radians(left - last_left) * WHEEL_RADIUS
            step_right = math.radians(right - last_right) * WHEEL_RADIUS
            forward = (step_left + step_right) / 2
            turn = math.degrees((step_right - step_left) / WHEEL_DISTANCE)
            middle = math.radians(self.pose[2] + turn / 2)
            self.pose[0] += forward * math.cos(middle)
            self.pose[1] += forward * math.sin(middle)
            self.pose[2] = (self.pose[2] + turn + 180) % 360 - 180
            elapsed = max(now - last_time, 1e-6)
            self.speed = (forward / elapsed, turn / elapsed)
        self._last = (left, right, now)


def open_device(options, log):
    driver = yarp.PolyDriver()
    waiting = False
    while not driver.open(options):
        if not waiting:
            log("Waiting for {0}...".format(options.find("remote").toString() or options.find("device").toString()))
            waiting = True
        time.sleep(1.0)
    return driver


def board(remote, local, log):
    options = yarp.Property()
    options.put("device", "controlBoard_nwc_yarp")
    options.put("remote", remote)
    options.put("local", local)
    return open_device(options, log)


def frame_client(log):
    options = yarp.Property()
    options.put("device", "frameTransformClient")
    options.put("ft_client_prefix", "/fakeRobotState")
    options.put("local_rpc", "/fakeRobotState/frames/rpc")
    options.put("config_name", "ftc_yarp_only.xml")
    return open_device(options, log)


def encoders(view, count):
    values = yarp.Vector(count)
    return [values[i] for i in range(count)] if view.getEncoders(values.data()) else None


def main():
    log = lambda text: print(text, flush=True)
    network = yarp.Network()    # must live as long as the ports
    if not network.checkNetwork():
        sys.exit("Error! YARP name server not found. Is yarpserver running?")
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, lambda *_: sys.exit(0))

    odometry_port = yarp.BufferedPortBottle()
    localization_port = yarp.BufferedPortBottle()
    laser_port = yarp.BufferedPortBottle()
    ports = (odometry_port, localization_port, laser_port)
    drivers = []
    try:
        # The odometry port first: the localization connects to it when it starts
        for port, name in ((odometry_port, ODOMETRY_OUT), (localization_port, LOCALIZATION_IN),
                           (laser_port, LASER_LOCATION_OUT)):
            if not port.open(name):
                sys.exit("Error! Cannot open the port {0}".format(name))
        wheels = board(WHEELS, "/fakeRobotState/wheels", log)
        head = board(HEAD, "/fakeRobotState/head", log)
        frames_driver = frame_client(log)
        drivers += [wheels, head, frames_driver]
        wheel_encoders, head_encoders = wheels.viewIEncoders(), head.viewIEncoders()
        frames = frames_driver.viewIFrameTransform()
        log("The fake robot state is running")

        odometry = Odometry()
        location = None     # x, y, theta in the map
        next_time = time.monotonic()
        while True:
            now = time.monotonic()
            wheel_values = encoders(wheel_encoders, 2)
            if wheel_values:
                odometry.update(wheel_values[0], wheel_values[1], now)
                odometry_bottle(odometry_port.prepare(), odometry.pose, odometry.speed)
                odometry_port.write()

            # Connect to the localization when it appears, and again if it restarts
            if localization_port.getInputCount() == 0 and yarp.Network.exists(LOCALIZATION_OUT):
                yarp.Network.connect(LOCALIZATION_OUT, LOCALIZATION_IN)
            if laser_port.getOutputCount() == 0 and yarp.Network.exists(LASER_LOCATION_IN):
                yarp.Network.connect(LASER_LOCATION_OUT, LASER_LOCATION_IN)
            message = localization_port.read(False)
            while message is not None:      # keep the latest: map_id x y theta ...
                location = (message.get(1).asFloat64(), message.get(2).asFloat64(), message.get(3).asFloat64())
                message = localization_port.read(False)
            if location is not None:
                bottle = laser_port.prepare()
                bottle.clear()
                for value in location:
                    bottle.addFloat64(value)
                laser_port.write()
                frames.setTransform("ground_link", "map", matrix(ground_in_map(*location)))

            head_values = encoders(head_encoders, 2)
            if head_values:
                frames.setTransform("depth_center", "ground_link", matrix(camera_in_ground(*head_values)))

            next_time += PERIOD
            time.sleep(max(next_time - time.monotonic(), 0.0))
            next_time = max(next_time, time.monotonic() - PERIOD)
    finally:
        for driver in drivers:
            driver.close()
        for port in ports:
            port.close()


if __name__ == "__main__":
    main()
