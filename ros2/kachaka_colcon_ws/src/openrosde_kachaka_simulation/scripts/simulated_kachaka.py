#!/usr/bin/env python3

#################################################################################

# Serve the gRPC interface of a Kachaka without any robot, so that the bridge to ROS 2 and the behaviors run on any computer and in CI.
# The simulated robot drives in straight lines inside a small room, without avoiding anything, and answers every method that the bridge calls.
# It listens on this computer only unless '--address' says otherwise, and it never opens a connection to a real robot.
# Usage: simulated_kachaka.py [--address <host:port>] [--speed-factor <factor>]

#################################################################################

import argparse
import json
import math
import struct
import sys
import threading
import time
import zlib
from concurrent import futures
from pathlib import Path

import grpc

# Find the modules that 'protoc' generated from 'kachaka-api.proto' when this package was built.
sys.path.insert(0, str(Path(__file__).resolve().parent / 'generated'))

import kachaka_api_pb2 as pb  # noqa: E402
import kachaka_api_pb2_grpc as pb_grpc  # noqa: E402

#################################################################################

# Limits of the Kachaka, as the bridge and the API of the robot define them.
MAX_LINEAR_VELOCITY = 0.3  # [m/s]
MAX_ANGULAR_VELOCITY = 1.57  # [rad/s]

# Error codes of the Kachaka that this simulated robot reports.
ERROR_NOT_IN_TELEOP_MODE = 13151
ERROR_NOT_DOCKED = 14606
# Error codes of this simulated robot alone, for a command or a target that it does not know, and for a command that the client canceled.
ERROR_UNKNOWN_TARGET = 99001
ERROR_CANCELED = 99002

# Longest time that a call waits for new data, which is shorter than the deadline of 5 s of the bridge.
LONGEST_WAIT = 4.0  # [s]

# Shortest time that a command stays running, since a client that polls the state has to see it.
SHORTEST_COMMAND = 0.5  # [s]

# Time after which the robot stops when no new velocity arrives.
VELOCITY_TIMEOUT = 0.5  # [s]

# Room of the simulated robot in the frame 'map', as '(x_min, y_min, x_max, y_max)', and the pillars inside, in meters.
ROOM = (-1.0, -2.0, 5.0, 3.0)
PILLARS = [(1.2, 1.4, 1.5, 1.7), (3.4, -1.4, 3.7, -1.1)]
MAP_RESOLUTION = 0.05
MAP_MARGIN = 0.5

# Colors of the map of the Kachaka, which the bridge translates into an occupancy grid.
MAP_OCCUPIED, MAP_FREE, MAP_UNKNOWN = 174, 253, 234

LOCATIONS = [
    ('home', 'Charger', (0.0, 0.0, 0.0), pb.LOCATION_TYPE_CHARGER),
    ('L01', 'Meeting table', (3.0, 1.0, 0.0), pb.LOCATION_TYPE_UNSPECIFIED),
    ('L02', 'Entrance', (1.0, -1.0, 1.57), pb.LOCATION_TYPE_UNSPECIFIED),
    ('S01_home', 'Shelf home', (2.0, -1.0, 0.0), pb.LOCATION_TYPE_SHELF_HOME),
]
SHELVES = [('S01', 'Shelf', 'S01_home')]

ERROR_CODES = [
    (ERROR_NOT_IN_TELEOP_MODE, 'Manual control is not enabled'),
    (ERROR_NOT_DOCKED, 'Kachaka is not docked with a furniture'),
    (ERROR_UNKNOWN_TARGET, 'The simulated robot does not know this command or this target'),
    (ERROR_CANCELED, 'The client canceled the command'),
]

#################################################################################


def wrap_angle(angle):
    """Bring an angle between -pi and pi."""
    return math.atan2(math.sin(angle), math.cos(angle))


def encode_png(width, height, bit_depth, color_type, rows):
    """Encode rows of raw pixels as a PNG image, so that this script needs no image library."""

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))

    header = struct.pack('>IIBBBBB', width, height, bit_depth, color_type, 0, 0, 0)
    pixels = b''.join(b'\0' + row for row in rows)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) + chunk(b'IDAT', zlib.compress(pixels, 1)) + chunk(b'IEND', b'')


#################################################################################


class SimulatedRobot:
    """Hold the state of the robot, and move it at the pace of the clock."""

    def __init__(self, speed_factor):
        self.changed = threading.Condition()
        self.speed_factor = speed_factor
        self.pose = [0.0, 0.0, 0.0]
        self.velocity = [0.0, 0.0]
        self.velocity_time = 0.0
        self.manual_control = False
        self.auto_homing = True
        self.docked_shelf = None
        self.shelf_poses = {shelf_id: list(self.location_pose(home)) for shelf_id, _, home in SHELVES}
        # The command that runs, and a number that changes with the state, which the clients use as a cursor.
        self.command = None
        self.command_id = ''
        self.command_count = 0
        self.command_cursor = 1
        self.canceled = threading.Event()
        # The last command that ended, as its number, its error code, and the command itself.
        self.last_result = ('', 0, None)
        self.result_cursor = 1
        self.errors = []
        self.errors_cursor = 1
        threading.Thread(target=self.follow_velocity, daemon=True).start()

    @staticmethod
    def location_pose(location_id):
        """Return the pose of a location, or 'None' when nothing has this name."""
        return next((pose for name, _, pose, _ in LOCATIONS if name == location_id), None)

    def follow_velocity(self):
        """Apply the velocity of the manual control, and stop when the client goes silent."""
        period = 0.02
        while True:
            time.sleep(period)
            with self.changed:
                if self.command is None and self.manual_control:
                    if time.monotonic() - self.velocity_time > VELOCITY_TIMEOUT:
                        self.velocity = [0.0, 0.0]
                    self.advance(period)

    def advance(self, period):
        """Move the robot for a short time at its current velocity, with the shelf that it carries, and keep it in the room."""
        linear, angular = self.velocity
        x, y, theta = self.pose
        x += linear * math.cos(theta) * period
        y += linear * math.sin(theta) * period
        self.pose = [min(max(x, ROOM[0] + 0.2), ROOM[2] - 0.2), min(max(y, ROOM[1] + 0.2), ROOM[3] - 0.2), wrap_angle(theta + angular * period)]
        if self.docked_shelf:
            self.shelf_poses[self.docked_shelf] = list(self.pose)

    #################################################################################

    def start(self, command, cancel_all):
        """Start a command in its own thread, after the one that runs when the client asks to cancel it, and return its number and an error code."""
        target_error = self.check(command)
        if target_error:
            return '', target_error
        with self.changed:
            if self.command is not None and cancel_all:
                self.canceled.set()
            while self.command is not None:
                self.changed.wait()
            self.command = command
            self.command_count += 1
            self.command_id = str(self.command_count)
            self.command_cursor += 1
            self.manual_control = False
            self.canceled.clear()
            self.changed.notify_all()
            print(f"Command {self.command_id}: {command.WhichOneof('command')}", flush=True)
            threading.Thread(target=self.execute, args=(command,), daemon=True).start()
            return self.command_id, 0

    def check(self, command):
        """Return the error code of a command that names something unknown, or '0'."""
        name = command.WhichOneof('command')
        detail = getattr(command, name) if name else None
        shelves = [shelf_id for shelf_id, _, _ in SHELVES]
        if name is None:
            return ERROR_UNKNOWN_TARGET
        if name == 'move_to_location_command' and self.location_pose(detail.target_location_id) is None:
            return ERROR_UNKNOWN_TARGET
        if name == 'move_shelf_command' and (detail.target_shelf_id not in shelves or self.location_pose(detail.destination_location_id) is None):
            return ERROR_UNKNOWN_TARGET
        if name == 'return_shelf_command' and detail.target_shelf_id and detail.target_shelf_id not in shelves:
            return ERROR_UNKNOWN_TARGET
        if name == 'undock_shelf_command' and not self.docked_shelf:
            return ERROR_NOT_DOCKED
        if name == 'move_by_velocity_with_muted_sensors_command':
            return ERROR_UNKNOWN_TARGET
        return 0

    def execute(self, command):
        """Run one command to its end, or until the client cancels it."""
        started = time.monotonic()
        name = command.WhichOneof('command')
        detail = getattr(command, name)
        if name == 'move_to_location_command':
            self.drive_to(*self.location_pose(detail.target_location_id))
        elif name == 'return_home_command':
            self.drive_to(*self.location_pose('home'))
        elif name == 'move_to_pose_command':
            self.drive_to(detail.x, detail.y, detail.yaw)
        elif name == 'move_forward_command':
            self.drive_straight(detail.distance_meter, detail.speed or MAX_LINEAR_VELOCITY)
        elif name == 'rotate_in_place_command':
            self.turn_to(self.pose[2] + detail.angle_radian)
        elif name == 'move_shelf_command':
            self.carry(detail.target_shelf_id, detail.destination_location_id, detail.undock_on_destination)
        elif name == 'return_shelf_command':
            shelf_id = detail.target_shelf_id or self.docked_shelf or SHELVES[0][0]
            self.carry(shelf_id, next(home for name, _, home in SHELVES if name == shelf_id), True)
        elif name == 'dock_shelf_command':
            self.docked_shelf = SHELVES[0][0]
        elif name == 'undock_shelf_command':
            self.docked_shelf = None
        elif name == 'speak_command':
            print(f'Speech: {detail.text}', flush=True)
            self.canceled.wait(1.0 / self.speed_factor)
        elif name == 'lock_command':
            self.canceled.wait(detail.duration_sec)
        self.canceled.wait(max(0.0, SHORTEST_COMMAND - (time.monotonic() - started)))
        with self.changed:
            outcome = 'canceled' if self.canceled.is_set() else 'completed'
            self.last_result = (self.command_id, ERROR_CANCELED if self.canceled.is_set() else 0, command)
            self.result_cursor += 1
            self.velocity = [0.0, 0.0]
            self.command = None
            self.command_cursor += 1
            self.changed.notify_all()
        print(f"Command {self.command_id}: {outcome} at ({self.pose[0]:.2f}, {self.pose[1]:.2f}, {self.pose[2]:.2f})", flush=True)

    def carry(self, shelf_id, location_id, undock):
        """Drive to a shelf, take it, and drive it to a location."""
        if self.docked_shelf != shelf_id:
            self.drive_to(*self.shelf_poses[shelf_id])
            if self.canceled.is_set():
                return
            self.docked_shelf = shelf_id
        self.drive_to(*self.location_pose(location_id))
        if undock and not self.canceled.is_set():
            self.docked_shelf = None

    def drive_to(self, x, y, theta):
        """Turn to a pose, drive to it in a straight line, and take its heading."""
        distance = math.hypot(x - self.pose[0], y - self.pose[1])
        if distance > 0.01:
            self.turn_to(math.atan2(y - self.pose[1], x - self.pose[0]))
            self.drive_straight(distance, MAX_LINEAR_VELOCITY)
        self.turn_to(theta)

    def turn_to(self, theta):
        """Turn in place until the robot has this heading."""
        angle = wrap_angle(theta - self.pose[2])
        self.move(0.0, math.copysign(MAX_ANGULAR_VELOCITY, angle), abs(angle) / MAX_ANGULAR_VELOCITY)

    def drive_straight(self, distance, speed):
        """Drive forward, or backward for a negative distance."""
        speed = min(abs(speed), MAX_LINEAR_VELOCITY)
        self.move(math.copysign(speed, distance), 0.0, abs(distance) / speed)

    def move(self, linear, angular, duration):
        """Hold a velocity for a time, which ends early when the client cancels the command."""
        while duration > 0.0 and not self.canceled.is_set():
            period = min(0.02 * self.speed_factor, duration)
            time.sleep(0.02)
            with self.changed:
                self.velocity = [linear, angular]
                self.advance(period)
            duration -= period
        with self.changed:
            self.velocity = [0.0, 0.0]


#################################################################################


class SimulatedKachaka(pb_grpc.KachakaApiServicer):
    """Answer the methods of the API that the bridge to ROS 2 calls."""

    def __init__(self, robot):
        self.robot = robot
        self.map = self.draw_map()

    @staticmethod
    def wait_period(request, period):
        """Wait until data that changes with a period is newer than the cursor of the client, and return its time in nanoseconds."""
        period = int(period * 1e9)
        while True:
            now = time.time_ns()
            stamp = now - now % period
            if stamp != request.metadata.cursor:
                return stamp
            time.sleep((period - now % period) / 1e9)

    def wait_change(self, request, name):
        """Wait until the state behind a cursor of the robot changes, or until the longest wait is over, and return the cursor."""
        deadline = time.monotonic() + LONGEST_WAIT
        with self.robot.changed:
            while getattr(self.robot, name) == request.metadata.cursor and time.monotonic() < deadline:
                self.robot.changed.wait(deadline - time.monotonic())
            return getattr(self.robot, name)

    @staticmethod
    def wait_constant(request, context):
        """Answer the first call for data that never changes, and let the later ones wait until their deadline, as the robot does."""
        while request.metadata.cursor == 1 and context.is_active():
            time.sleep(0.2)
        return pb.Metadata(cursor=1)

    #################################################################################

    def GetRobotSerialNumber(self, request, context):
        return pb.GetRobotSerialNumberResponse(metadata=self.wait_constant(request, context), serial_number='SIMULATED')

    def GetRobotVersion(self, request, context):
        return pb.GetRobotVersionResponse(metadata=self.wait_constant(request, context), version='simulated')

    def GetRobotPose(self, request, context):
        stamp = self.wait_period(request, 0.1)
        x, y, theta = self.robot.pose
        return pb.GetRobotPoseResponse(metadata=pb.Metadata(cursor=stamp), pose=pb.Pose(x=x, y=y, theta=theta))

    def GetBatteryInfo(self, request, context):
        stamp = self.wait_period(request, 1.0)
        return pb.GetBatteryInfoResponse(metadata=pb.Metadata(cursor=stamp), remaining_percentage=80.0, power_supply_status=pb.POWER_SUPPLY_STATUS_DISCHARGING)

    def GetRobotErrorCodeJson(self, request, context):
        codes = [{'code': code, 'title': title, 'description': '', 'title_en': title, 'description_en': '', 'error_type': 'Error', 'ref_url': ''} for code, title in ERROR_CODES]
        return pb.GetRobotErrorCodeJsonResponse(json=json.dumps(codes), result=pb.Result(success=True))

    def GetError(self, request, context):
        cursor = self.wait_change(request, 'errors_cursor')
        return pb.GetErrorResponse(metadata=pb.Metadata(cursor=cursor), error_codes=self.robot.errors)

    def IsReady(self, request, context):
        return pb.IsReadyResponse(ready=True)

    #################################################################################

    def GetPngMap(self, request, context):
        return pb.GetPngMapResponse(metadata=self.wait_constant(request, context), map=self.map)

    def GetLocations(self, request, context):
        locations = [pb.Location(id=location_id, name=name, pose=pb.Pose(x=x, y=y, theta=theta), type=kind) for location_id, name, (x, y, theta), kind in LOCATIONS]
        return pb.GetLocationsResponse(metadata=self.wait_constant(request, context), locations=locations, default_location_id='L01')

    def GetShelves(self, request, context):
        stamp = self.wait_period(request, 1.0)
        shelves = []
        for shelf_id, name, home in SHELVES:
            x, y, theta = self.robot.shelf_poses[shelf_id]
            shelves.append(pb.Shelf(id=shelf_id, name=name, pose=pb.Pose(x=x, y=y, theta=theta), size=pb.ShelfSize(width=0.4, depth=0.4, height=0.7), home_location_id=home, speed_mode=pb.SHELF_SPEED_MODE_NORMAL))
        return pb.GetShelvesResponse(metadata=pb.Metadata(cursor=stamp), shelves=shelves)

    @staticmethod
    def draw_map():
        """Draw the room as the PNG image that the robot serves, whose first row is the top of the map."""
        x_min, y_min = ROOM[0] - MAP_MARGIN, ROOM[1] - MAP_MARGIN
        width = round((ROOM[2] - ROOM[0] + 2 * MAP_MARGIN) / MAP_RESOLUTION)
        height = round((ROOM[3] - ROOM[1] + 2 * MAP_MARGIN) / MAP_RESOLUTION)
        rows = []
        for row in reversed(range(height)):
            y = y_min + (row + 0.5) * MAP_RESOLUTION
            line = bytearray()
            for column in range(width):
                x = x_min + (column + 0.5) * MAP_RESOLUTION
                inside = ROOM[0] <= x <= ROOM[2] and ROOM[1] <= y <= ROOM[3]
                near_wall = min(x - ROOM[0], ROOM[2] - x, y - ROOM[1], ROOM[3] - y) < MAP_RESOLUTION
                in_pillar = any(left <= x <= right and bottom <= y <= top for left, bottom, right, top in PILLARS)
                line.append(MAP_UNKNOWN if not inside else MAP_OCCUPIED if near_wall or in_pillar else MAP_FREE)
            rows.append(bytes(line))
        return pb.Map(data=encode_png(width, height, 8, 0, rows), name='Simulated room', resolution=MAP_RESOLUTION, width=width, height=height, origin=pb.Pose(x=x_min, y=y_min, theta=0.0))

    #################################################################################

    def header(self, stamp, frame_id):
        return pb.RosHeader(stamp_nsec=stamp, frame_id=frame_id)

    def odometry(self, stamp):
        x, y, theta = self.robot.pose
        linear, angular = self.robot.velocity
        pose = pb.Pose3d(position=pb.Vector3(x=x, y=y), orientation=pb.Quaternion(z=math.sin(theta / 2), w=math.cos(theta / 2)))
        twist = pb.Twist(linear=pb.Vector3(x=linear), angular=pb.Vector3(z=angular))
        return pb.RosOdometry(header=self.header(stamp, 'odom'), child_frame_id='base_footprint', pose=pb.Pose3dWithCovariance(pose=pose, covariance=[0.0] * 36), twist=pb.TwistWithCovariance(twist=twist, covariance=[0.0] * 36))

    def GetRosOdometry(self, request, context):
        stamp = self.wait_period(request, 0.05)
        return pb.GetRosOdometryResponse(metadata=pb.Metadata(cursor=stamp), odometry=self.odometry(stamp))

    def GetRosWheelOdometry(self, request, context):
        stamp = self.wait_period(request, 0.05)
        return pb.GetRosWheelOdometryResponse(metadata=pb.Metadata(cursor=stamp), odometry=self.odometry(stamp))

    def GetRosImu(self, request, context):
        stamp = self.wait_period(request, 0.05)
        theta = self.robot.pose[2]
        imu = pb.RosImu(header=self.header(stamp, 'imu_link'), orientation=pb.Quaternion(z=math.sin(theta / 2), w=math.cos(theta / 2)), orientation_covariance=[0.0] * 9, angular_velocity=pb.Vector3(z=self.robot.velocity[1]), angular_velocity_covariance=[0.0] * 9, linear_acceleration=pb.Vector3(z=9.81), linear_acceleration_covariance=[0.0] * 9)
        return pb.GetRosImuResponse(metadata=pb.Metadata(cursor=stamp), imu=imu)

    def GetRosLaserScan(self, request, context):
        stamp = self.wait_period(request, 0.1)
        x, y, theta = self.robot.pose
        count = 360
        ranges = [self.cast_ray(x, y, theta - math.pi + index * 2 * math.pi / count) for index in range(count)]
        scan = pb.RosLaserScan(header=self.header(stamp, 'laser_frame'), angle_min=-math.pi, angle_max=math.pi - 2 * math.pi / count, angle_increment=2 * math.pi / count, scan_time=0.1, range_min=0.05, range_max=12.0, ranges=ranges, intensities=[100.0] * count)
        return pb.GetRosLaserScanResponse(metadata=pb.Metadata(cursor=stamp), scan=scan)

    @staticmethod
    def cast_ray(x, y, angle):
        """Return the distance from a point to the closest wall or pillar along an angle."""
        dx, dy = math.cos(angle), math.sin(angle)
        nearest = math.inf
        for left, bottom, right, top in [ROOM, *PILLARS]:
            for edge, start, step, other_start, other_step, low, high in ((left, x, dx, y, dy, bottom, top), (right, x, dx, y, dy, bottom, top), (bottom, y, dy, x, dx, left, right), (top, y, dy, x, dx, left, right)):
                if abs(step) > 1e-9:
                    distance = (edge - start) / step
                    if 0.0 < distance < nearest and low <= other_start + distance * other_step <= high:
                        nearest = distance
        return nearest

    #################################################################################

    # Serve small test images, whose colors move with the time, so that a client sees a live camera.

    WIDTH, HEIGHT = 160, 90

    def camera_info(self, frame_id):
        focal, center_x, center_y = 100.0, self.WIDTH / 2, self.HEIGHT / 2
        return pb.RosCameraInfo(header=self.header(time.time_ns(), frame_id), height=self.HEIGHT, width=self.WIDTH, distortion_model='plumb_bob', D=[0.0] * 5, K=[focal, 0, center_x, 0, focal, center_y, 0, 0, 1], R=[1, 0, 0, 0, 1, 0, 0, 0, 1], P=[focal, 0, center_x, 0, 0, focal, center_y, 0, 0, 0, 1, 0])

    def color_rows(self, stamp):
        shift = stamp // 20_000_000
        return [bytes(value for column in range(self.WIDTH) for value in ((column + shift) % 256, row * 255 // self.HEIGHT, 128)) for row in range(self.HEIGHT)]

    def depth_rows(self, order):
        return [struct.pack(f'{order}{self.WIDTH}H', *([500 + 20 * row] * self.WIDTH)) for row in range(self.HEIGHT)]

    def color_image(self, request, frame_id, response):
        stamp = self.wait_period(request, 0.2)
        image = pb.RosImage(header=self.header(stamp, frame_id), height=self.HEIGHT, width=self.WIDTH, encoding='rgb8', step=3 * self.WIDTH, data=b''.join(self.color_rows(stamp)))
        return response(metadata=pb.Metadata(cursor=stamp), image=image)

    def color_compressed(self, request, frame_id, response):
        stamp = self.wait_period(request, 0.2)
        image = pb.RosCompressedImage(header=self.header(stamp, frame_id), format='png', data=encode_png(self.WIDTH, self.HEIGHT, 8, 2, self.color_rows(stamp)))
        return response(metadata=pb.Metadata(cursor=stamp), image=image)

    def GetFrontCameraRosCameraInfo(self, request, context):
        return pb.GetFrontCameraRosCameraInfoResponse(metadata=pb.Metadata(cursor=1), camera_info=self.camera_info('camera_front_link'))

    def GetFrontCameraRosImage(self, request, context):
        return self.color_image(request, 'camera_front_link', pb.GetFrontCameraRosImageResponse)

    def GetFrontCameraRosCompressedImage(self, request, context):
        return self.color_compressed(request, 'camera_front_link', pb.GetFrontCameraRosCompressedImageResponse)

    def GetBackCameraRosCameraInfo(self, request, context):
        return pb.GetBackCameraRosCameraInfoResponse(metadata=pb.Metadata(cursor=1), camera_info=self.camera_info('camera_back_link'))

    def GetBackCameraRosImage(self, request, context):
        return self.color_image(request, 'camera_back_link', pb.GetBackCameraRosImageResponse)

    def GetBackCameraRosCompressedImage(self, request, context):
        return self.color_compressed(request, 'camera_back_link', pb.GetBackCameraRosCompressedImageResponse)

    def GetTofCameraRosCameraInfo(self, request, context):
        return pb.GetTofCameraRosCameraInfoResponse(metadata=pb.Metadata(cursor=1), camera_info=self.camera_info('tof_link'))

    def GetTofCameraRosImage(self, request, context):
        stamp = self.wait_period(request, 0.2)
        image = pb.RosImage(header=self.header(stamp, 'tof_link'), height=self.HEIGHT, width=self.WIDTH, encoding='16UC1', step=2 * self.WIDTH, data=b''.join(self.depth_rows('<')))
        return pb.GetTofCameraRosImageResponse(metadata=pb.Metadata(cursor=stamp), image=image, is_available=True)

    def GetTofCameraRosCompressedImage(self, request, context):
        stamp = self.wait_period(request, 0.2)
        image = pb.RosCompressedImage(header=self.header(stamp, 'tof_link'), format='16UC1; png', data=encode_png(self.WIDTH, self.HEIGHT, 16, 0, self.depth_rows('>')))
        return pb.GetTofCameraRosCompressedImageResponse(metadata=pb.Metadata(cursor=stamp), image=image, is_available=True)

    def GetObjectDetection(self, request, context):
        stamp = self.wait_period(request, 0.5)
        person = pb.ObjectDetection(label=pb.OBJECT_LABEL_PERSON, roi=pb.RegionOfInterest(x_offset=60, y_offset=20, height=60, width=30), score=0.9, distance_median=1.5)
        return pb.GetObjectDetectionResponse(metadata=pb.Metadata(cursor=stamp), header=self.header(stamp, 'camera_front_link'), objects=[person])

    #################################################################################

    def GetStaticTransform(self, request, context):
        # The static transforms of the body come from the description of the robot, so this simulated robot adds none.
        return pb.GetStaticTransformResponse(metadata=self.wait_constant(request, context))

    def GetDynamicTransform(self, request, context):
        while context.is_active():
            stamp = time.time_ns()
            x, y, theta = self.robot.pose
            identity = pb.Quaternion(w=1.0)
            yield pb.GetDynamicTransformResponse(transforms=[
                pb.RosTransformStamped(header=self.header(stamp, 'map'), child_frame_id='odom', translation=pb.Vector3(), rotation=identity),
                pb.RosTransformStamped(header=self.header(stamp, 'odom'), child_frame_id='base_footprint', translation=pb.Vector3(x=x, y=y), rotation=pb.Quaternion(z=math.sin(theta / 2), w=math.cos(theta / 2))),
            ])
            time.sleep(0.05)

    #################################################################################

    def StartCommand(self, request, context):
        command_id, error_code = self.robot.start(request.command, request.cancel_all)
        return pb.StartCommandResponse(result=pb.Result(success=error_code == 0, error_code=error_code), command_id=command_id)

    def CancelCommand(self, request, context):
        with self.robot.changed:
            command = self.robot.command
            if command is not None:
                self.robot.canceled.set()
        print('Cancel', flush=True)
        return pb.CancelCommandResponse(result=pb.Result(success=True), command=command)

    def GetCommandState(self, request, context):
        cursor = self.wait_change(request, 'command_cursor')
        with self.robot.changed:
            command = self.robot.command
            return pb.GetCommandStateResponse(metadata=pb.Metadata(cursor=cursor), state=pb.COMMAND_STATE_PENDING if command is None else pb.COMMAND_STATE_RUNNING, command=command, command_id=self.robot.command_id)

    def GetLastCommandResult(self, request, context):
        cursor = self.wait_change(request, 'result_cursor')
        with self.robot.changed:
            command_id, error_code, command = self.robot.last_result
            return pb.GetLastCommandResultResponse(metadata=pb.Metadata(cursor=cursor), result=pb.Result(success=error_code == 0, error_code=error_code), command=command, command_id=command_id)

    def SetManualControlEnabled(self, request, context):
        with self.robot.changed:
            self.robot.manual_control = request.enable
            self.robot.velocity = [0.0, 0.0]
        print(f"Manual control: {'on' if request.enable else 'off'}", flush=True)
        return pb.SetManualControlEnabledResponse(result=pb.Result(success=True))

    def SetRobotVelocity(self, request, context):
        with self.robot.changed:
            if not self.robot.manual_control:
                return pb.SetRobotVelocityResponse(result=pb.Result(success=False, error_code=ERROR_NOT_IN_TELEOP_MODE))
            self.robot.velocity = [min(max(request.linear, -1.0), 1.0) * MAX_LINEAR_VELOCITY, min(max(request.angular, -1.0), 1.0) * MAX_ANGULAR_VELOCITY]
            self.robot.velocity_time = time.monotonic()
        return pb.SetRobotVelocityResponse(result=pb.Result(success=True))

    def SetAutoHomingEnabled(self, request, context):
        self.robot.auto_homing = request.enable
        return pb.SetAutoHomingEnabledResponse(result=pb.Result(success=True))

    def SetFrontTorchIntensity(self, request, context):
        return pb.SetFrontTorchIntensityResponse(result=pb.Result(success=True))

    def SetBackTorchIntensity(self, request, context):
        return pb.SetBackTorchIntensityResponse(result=pb.Result(success=True))


#################################################################################


def main():
    parser = argparse.ArgumentParser(description='Serve the gRPC interface of a Kachaka without any robot.')
    parser.add_argument('--address', default='127.0.0.1:26400', help='Address to listen on, which only this computer reaches by default.')
    parser.add_argument('--speed-factor', type=float, default=1.0, help='Factor on the speed of the commands, so that the checks take less time.')
    # Ignore the arguments that a launch file of ROS 2 adds, such as '--ros-args'.
    arguments, _ = parser.parse_known_args()

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=64))
    pb_grpc.add_KachakaApiServicer_to_server(SimulatedKachaka(SimulatedRobot(arguments.speed_factor)), server)
    if not server.add_insecure_port(arguments.address):
        sys.exit(f"The simulated Kachaka cannot listen on '{arguments.address}'.")
    server.start()
    print(f"The simulated Kachaka listens on '{arguments.address}'.", flush=True)
    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        server.stop(0)


if __name__ == '__main__':
    main()
