#!/usr/bin/env python3
"""Check the bridge of the Kachaka and the example behavior against the simulated robot, as part of the CI of OpenRoSDE.

'ci/check-simulated-robot.bash' starts the simulated robot and the bridge, in a container without network, then runs this client, which checks:
- that every topic of the bridge brings data, with the map, the locations, the laser scan, the images, and the transforms,
- that a command to a location moves the robot there, and that an unknown location is refused with the error of the robot,
- that the robot follows '/kachaka/manual_control/cmd_vel', and stops when nothing arrives any more,
- that a cancel stops the robot at once, while the bridge keeps running and takes the next command,
- that the bridge refuses a command that would wait behind another one, and that a command with 'cancel_all' or a pose of RViz replaces the one that runs,
- that the bridge follows a command through a silence of the robot, and stops the robot once it answers again when a cancel, or the answer to a new command, was lost meanwhile,
- that the state of FlexBE sends the robot to a pose, and refuses a text that is no pose,
- that the example behavior of FlexBE goes through its three states, with the identifier and with the name of a location, and fails on an unknown location,
- that the robot stops when the bridge ends during a command,
- and that the bridge ends without a crash once the robot is gone, whose nodes then stop streams that ended already.

Usage: check-simulated-robot.py --bridge-log <file> [--behavior-log <file>]
"""
import argparse
import contextlib
import math
import os
import signal
import sys
import threading
import time
from pathlib import Path

import grpc
import rclpy
from ament_index_python.packages import get_package_prefix
from action_msgs.msg import GoalStatus
from diagnostic_msgs.msg import DiagnosticArray
from flexbe_core.proxy import shutdown_proxies
from geometry_msgs.msg import PoseStamped, Twist
from kachaka_interfaces.action import ExecKachakaCommand
from kachaka_interfaces.msg import KachakaCommand, LocationList, ObjectDetectionListStamped, ShelfList
from nav_msgs.msg import OccupancyGrid, Odometry
from openrosde_kachaka_flexbe_behaviors.kachaka_example_behavior_sm import KachakaExampleBehaviorSM
from openrosde_kachaka_flexbe_states.kachaka_command_state import KachakaCommandState
from rclpy.action import ActionClient
from rclpy.executors import ExternalShutdownException
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from sensor_msgs.msg import BatteryState, CameraInfo, CompressedImage, Image, Imu, LaserScan
from std_msgs.msg import String
from tf2_msgs.msg import TFMessage

# Find the modules that the simulated robot brings for its interface.
sys.path.insert(0, str(Path(get_package_prefix("openrosde_kachaka_simulation")) / "lib" / "openrosde_kachaka_simulation" / "generated"))

import kachaka_api_pb2 as pb  # noqa: E402
import kachaka_api_pb2_grpc as pb_grpc  # noqa: E402

ROBOT_ADDRESS = "127.0.0.1:26400"
BRIDGE_PROCESS = b"__node:=grpc_ros2_bridge_container"
ROBOT_PROCESS = b"simulated_kachaka.py"
BRIDGE_LOG_NAME = "[component_container-"
NAMESPACE = "/kachaka/"
LATCHED = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
SENSOR = qos_profile_sensor_data
TOPICS = {
    "/tf": (TFMessage, QoSProfile(depth=10)),
    "/tf_static": (TFMessage, LATCHED),
    "robot_description": (String, LATCHED),
    "robot_info/version": (String, LATCHED),
    "robot_info/battery_state": (BatteryState, SENSOR),
    "mapping/map": (OccupancyGrid, LATCHED),
    "layout/locations/list": (LocationList, LATCHED),
    "layout/shelves/list": (ShelfList, LATCHED),
    "lidar/scan": (LaserScan, SENSOR),
    "imu/imu": (Imu, SENSOR),
    "odometry/odometry": (Odometry, SENSOR),
    "wheel_odometry/wheel_odometry": (Odometry, SENSOR),
    "front_camera/image_raw": (Image, SENSOR),
    "front_camera/image_raw/compressed": (CompressedImage, SENSOR),
    "front_camera/camera_info": (CameraInfo, SENSOR),
    "back_camera/image_raw": (Image, SENSOR),
    "back_camera/image_raw/compressed": (CompressedImage, SENSOR),
    "tof_camera/image_raw": (Image, SENSOR),
    "tof_camera/image_raw/compressedDepth": (CompressedImage, SENSOR),
    "tof_camera/camera_info": (CameraInfo, SENSOR),
    "object_detection/result": (ObjectDetectionListStamped, SENSOR),
    "diagnostics/error_status": (DiagnosticArray, QoSProfile(depth=10)),
}

# Locations of the simulated robot, and the pose that the cancel is tested on the way to, in meters.
LOCATION_IDS = ["home", "L01", "L02", "S01_home"]
L02 = (1.0, -1.0)
FAR_POSE = (4.0, 1.5)

# Time that the robot stays silent, in seconds: longer than the bridge waits for a lost command, and than it takes to send a command and to cancel it once.
SILENCE_SECONDS = 7
LONG_SILENCE_SECONDS = 12


class Checker:
    """A client of the bridge that records the topics and prints the result of each check."""

    def __init__(self):
        self.node = rclpy.create_node("check_simulated_robot")
        self.messages = {}
        self.counts = {}
        self.failures = 0
        for topic, (message_type, qos) in TOPICS.items():
            self.node.create_subscription(message_type, topic if topic.startswith("/") else NAMESPACE + topic, lambda message, topic=topic: self.record(topic, message), qos)
        self.velocity = self.node.create_publisher(Twist, NAMESPACE + "manual_control/cmd_vel", SENSOR)
        self.goal_pose = self.node.create_publisher(PoseStamped, NAMESPACE + "goal_pose", 5)
        self.commands = ActionClient(self.node, ExecKachakaCommand, NAMESPACE + "kachaka_command/execute")

    def record(self, topic, message):
        self.messages[topic] = message
        self.counts[topic] = self.counts.get(topic, 0) + 1

    def check(self, name, passed, detail=""):
        print(f"  {'ok  ' if passed else 'FAIL'}  {name}{f' ({detail})' if detail else ''}", flush=True)
        self.failures += not passed

    def position(self):
        position = self.messages["odometry/odometry"].pose.pose.position
        return position.x, position.y

    @staticmethod
    def wait_until(condition, timeout):
        deadline = time.monotonic() + timeout
        while not condition() and time.monotonic() < deadline:
            time.sleep(0.02)
        return condition()

    def wait_for(self, future, timeout):
        return future.result() if self.wait_until(future.done, timeout) else None

    def send(self, cancel_all=False, **fields):
        goal = ExecKachakaCommand.Goal(cancel_all=cancel_all, kachaka_command=KachakaCommand(**fields))
        return self.wait_for(self.commands.send_goal_async(goal), 5)

    def end_status(self, handle, timeout):
        result = self.wait_for(handle.get_result_async(), timeout) if handle else None
        return (result.status, result.result.error_code) if result else (None, None)

    ################################################################################

    def check_topics(self):
        self.wait_until(lambda: len(self.messages) == len(TOPICS), 60)
        missing = [topic for topic in TOPICS if topic not in self.messages]
        self.check(f"brings data on all {len(TOPICS)} topics of the bridge", not missing, f"missing: {', '.join(missing)}" if missing else "")
        if missing:
            return False
        self.check("shows free, occupied, and unknown cells in the map", set(self.messages["mapping/map"].data) == {-1, 0, 100})
        self.check("lists the locations of the robot", [location.id for location in self.messages["layout/locations/list"].locations] == LOCATION_IDS)
        self.check("measures ranges with the laser", min(self.messages["lidar/scan"].ranges) > 0)
        frames = {transform.header.frame_id + ">" + transform.child_frame_id for topic in ("/tf", "/tf_static") for transform in self.messages[topic].transforms}
        # The simulated cameras send 5 images a second, and a stream of the bridge that waits for another one brings far fewer.
        images = [topic for topic in TOPICS if "image_raw" in topic]
        before = {topic: self.counts[topic] for topic in images}
        time.sleep(5)
        rates = {topic: (self.counts[topic] - before[topic]) / 5 for topic in images}
        slow = [f"{topic} at {rate:.1f}" for topic, rate in rates.items() if rate < 2]
        self.check(f"brings at least 2 images a second on each of the {len(images)} image topics", not slow, ", ".join(slow))
        self.check("names the frames without a prefix", all("/" not in frame for frame in frames), ", ".join(sorted(frames)[:3]))
        return True

    def check_commands(self):
        self.check("offers the action of the commands", self.commands.wait_for_server(timeout_sec=10))
        status = self.end_status(self.send(command_type=KachakaCommand.MOVE_TO_LOCATION_COMMAND, move_to_location_command_target_location_id="L02"), 30)
        time.sleep(0.3)
        self.check("moves to a location", status[0] == GoalStatus.STATUS_SUCCEEDED and math.dist(self.position(), L02) < 0.05)
        status = self.end_status(self.send(command_type=KachakaCommand.MOVE_TO_LOCATION_COMMAND, move_to_location_command_target_location_id="nowhere"), 10)
        self.check("refuses an unknown location with the error of the robot", status[0] == GoalStatus.STATUS_ABORTED and status[1] != 0, f"error {status[1]}")

    def check_manual_control(self):
        start = self.position()
        twist = Twist()
        twist.linear.x = 0.2
        self.wait_until(lambda: self.velocity.get_subscription_count() > 0, 10)
        for _ in range(20):
            self.velocity.publish(twist)
            time.sleep(0.1)
        time.sleep(1)
        stopped = self.position()
        time.sleep(0.5)
        self.check("drives by hand, and stops when no velocity arrives any more", math.dist(start, stopped) > 0.2 and math.dist(stopped, self.position()) < 0.005)

    def check_cancel(self):
        far = {"command_type": KachakaCommand.MOVE_TO_POSE_COMMAND, "move_to_pose_command_x": FAR_POSE[0], "move_to_pose_command_y": FAR_POSE[1]}
        handle = self.send(**far)
        time.sleep(1.5)
        asked = self.position()
        asked_time = time.monotonic()
        self.wait_for(handle.cancel_goal_async(), 30)
        answer_seconds = time.monotonic() - asked_time
        status = self.end_status(handle, 10)
        time.sleep(0.5)
        self.check("stops the robot at once on a cancel", status[0] == GoalStatus.STATUS_CANCELED and answer_seconds < 1 and math.dist(asked, self.position()) < 0.3 and math.dist(self.position(), FAR_POSE) > 0.5, f"{math.dist(asked, self.position()):.2f} m after {answer_seconds:.1f} s")
        count = self.counts["lidar/scan"]
        self.check("keeps the bridge running after a cancel", self.wait_until(lambda: self.counts["lidar/scan"] > count + 5, 5))

        # A command that waits behind another one would start later, when no goal can cancel it any more.
        running = self.send(**far)
        time.sleep(1)
        waiting = self.send(command_type=KachakaCommand.RETURN_HOME_COMMAND)
        refused = waiting is not None and not waiting.accepted
        self.wait_for(running.cancel_goal_async(), 30)
        self.end_status(running, 10)
        time.sleep(0.5)
        stopped = self.position()
        time.sleep(1)
        self.check("refuses a command that would wait behind another one", refused and math.dist(stopped, self.position()) < 0.005, f"{math.dist(stopped, self.position()):.2f} m after the cancel")

        # A cancel right after a command reaches the robot before or after the command does, and stops it in both cases.
        early = []
        for _ in range(5):
            handle = self.send(cancel_all=True, **far)
            self.wait_for(handle.cancel_goal_async(), 30)
            early.append(self.end_status(handle, 10)[0])
        time.sleep(0.5)
        stopped = self.position()
        time.sleep(1)
        self.check("stops the robot on a cancel right after the command", early == [GoalStatus.STATUS_CANCELED] * 5 and math.dist(stopped, self.position()) < 0.005, f"{early}")

        # Replace a command that runs, with a command and with the pose of RViz.
        replaced = self.send(**far)
        time.sleep(1)
        pose = PoseStamped()
        pose.header.frame_id = "map"
        pose.pose.position.x, pose.pose.position.y = L02
        pose.pose.orientation.w = 1.0
        self.goal_pose.publish(pose)
        status = self.end_status(replaced, 10)
        arrived = self.wait_until(lambda: math.dist(self.position(), L02) < 0.05, 30)
        self.check("replaces a command that runs with a pose of RViz", status[0] == GoalStatus.STATUS_ABORTED and arrived)
        self.send(cancel_all=True, **far)
        time.sleep(1)
        status = self.end_status(self.send(cancel_all=True, command_type=KachakaCommand.RETURN_HOME_COMMAND), 30)
        time.sleep(0.3)
        self.check("replaces a command that runs with 'cancel_all'", status[0] == GoalStatus.STATUS_SUCCEEDED and math.dist(self.position(), (0, 0)) < 0.05)

    @contextlib.contextmanager
    def silence(self, seconds):
        # Hold the process of the simulated robot, whose calls then get no answer, as when the network fails, and which goes on with its command afterwards.
        pids = find_processes(ROBOT_PROCESS)
        for pid in pids:
            os.kill(pid, signal.SIGSTOP)
        deadline = time.monotonic() + seconds
        try:
            yield
            time.sleep(max(0.0, deadline - time.monotonic()))
        finally:
            for pid in pids:
                os.kill(pid, signal.SIGCONT)

    def check_silence(self):
        far = {"command_type": KachakaCommand.MOVE_TO_POSE_COMMAND, "move_to_pose_command_x": FAR_POSE[0], "move_to_pose_command_y": FAR_POSE[1]}

        def measure_stop():
            # Ask the simulated robot itself, since the topics of the bridge need a moment to come back after a silence.
            with grpc.insecure_channel(ROBOT_ADDRESS) as channel:
                robot = pb_grpc.KachakaApiStub(channel)
                poses = []
                for _ in range(2):
                    time.sleep(0.5)
                    pose = robot.GetRobotPose(pb.GetRequest(), timeout=5).pose
                    poses.append((pose.x, pose.y))
            moved, left = math.dist(*poses), math.dist(poses[1], FAR_POSE)
            return moved < 0.005 and left > 0.5, f"{moved:.2f} m after the end, {left:.2f} m before the goal"

        # A goal that ended during the silence would leave a robot that nothing stops.
        handle = self.send(cancel_all=True, **far)
        result = handle.get_result_async()
        time.sleep(1)
        with self.silence(SILENCE_SECONDS):
            pass
        time.sleep(0.5)
        still_open = not result.done()
        self.wait_for(handle.cancel_goal_async(), 10)
        status = self.end_status(handle, 10)
        stopped, detail = measure_stop()
        self.check(f"follows a command through {SILENCE_SECONDS} s without an answer of the robot", still_open and status[0] == GoalStatus.STATUS_CANCELED and stopped, f"status {status[0]}, {detail}")

        # The request to stop never arrives, so the bridge sends another one by itself.
        handle = self.send(cancel_all=True, **far)
        time.sleep(1)
        with self.silence(SILENCE_SECONDS):
            handle.cancel_goal_async()
        status = self.end_status(handle, 10)
        stopped, detail = measure_stop()
        self.check("stops the robot after a cancel that got lost", status[0] == GoalStatus.STATUS_CANCELED and stopped, f"status {status[0]}, {detail}")

        # The robot starts the command late, and neither its answer nor the first request to stop arrives.
        with self.silence(LONG_SILENCE_SECONDS):
            handle = self.send(cancel_all=True, **far)
        status = self.end_status(handle, 10)
        stopped, detail = measure_stop()
        self.check("stops the robot after a command whose answer got lost", status[0] == GoalStatus.STATUS_ABORTED and stopped, f"status {status[0]}, {detail}")
        self.end_status(self.send(cancel_all=True, command_type=KachakaCommand.RETURN_HOME_COMMAND), 30)
        time.sleep(0.3)

    def check_behavior(self, log_file):
        # Run the behavior in this process, as the engine of FlexBE does, without the engine, whose start the motion guard of the CI refuses.
        for location, wanted in (("L01", "finished"), ("Meeting table", "finished"), ("nowhere", "failed")):
            farthest = 0.0
            outcomes = []

            def run():
                with contextlib.redirect_stdout(log_file):
                    behavior = KachakaExampleBehaviorSM(self.node)
                    behavior.set_parameter("location", location)
                    behavior.set_up(1, 255, False)
                    behavior.prepare_for_execution()
                    behavior.confirm()
                    outcomes.append(behavior.execute())

            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            deadline = time.monotonic() + 40
            while thread.is_alive() and time.monotonic() < deadline:
                farthest = max(farthest, math.dist(self.position(), (0, 0)))
                time.sleep(0.02)
            moved = farthest > 3.0 and math.dist(self.position(), (0, 0)) < 0.05 if wanted == "finished" else farthest < 0.05
            self.check(f"ends the example behavior as '{wanted}' with the location '{location}'", outcomes == [wanted] and moved, f"outcome {outcomes}, {farthest:.2f} m away at most")

    def check_state(self):
        # After the behavior, whose start gives FlexBE the node of this client.
        state = KachakaCommandState(command="move_to_pose", target="1.0, -0.5, 1.57")
        state.on_enter(None)
        outcome = None
        deadline = time.monotonic() + 30
        while outcome is None and time.monotonic() < deadline:
            outcome = state.execute(None)
            time.sleep(0.05)
        state.on_exit(None)
        time.sleep(0.3)
        self.check("moves to a pose with the state of FlexBE", outcome == "done" and math.dist(self.position(), (1.0, -0.5)) < 0.05, f"outcome '{outcome}'")
        refused = []
        for target in ("", "1.0,2.0", "1.0,2.0,north", "1.0,2.0,nan"):
            try:
                KachakaCommandState(command="move_to_pose", target=target)
            except ValueError:
                refused.append(target)
        self.check("refuses a text that is no pose", len(refused) == 4, f"{len(refused)} of 4")

    def check_bridge_end(self, bridge_log):
        # End the bridge alone, as 'Ctrl+C' does in its pane, and ask the simulated robot itself, since its topics end with the bridge.
        far = {"command_type": KachakaCommand.MOVE_TO_POSE_COMMAND, "move_to_pose_command_x": FAR_POSE[0], "move_to_pose_command_y": FAR_POSE[1]}
        with grpc.insecure_channel(ROBOT_ADDRESS) as channel:
            robot = pb_grpc.KachakaApiStub(channel)

            def is_running():
                return robot.GetCommandState(pb.GetRequest(), timeout=5).state == pb.COMMAND_STATE_RUNNING

            self.send(cancel_all=True, **far)
            time.sleep(1)
            was_running = is_running()
            pids = find_processes(BRIDGE_PROCESS)
            for pid in pids:
                os.kill(pid, signal.SIGINT)
            asked_time = time.monotonic()
            stopped = self.wait_until(lambda: not is_running(), 5)
            seconds = time.monotonic() - asked_time
            pose = robot.GetRobotPose(pb.GetRequest(), timeout=5).pose
        self.check("stops the robot when the bridge ends", len(pids) == 1 and was_running and stopped and math.dist((pose.x, pose.y), FAR_POSE) > 0.5, f"{len(pids)} processes, after {seconds:.1f} s")

        # The bridge destroys its nodes once the robot is gone, and a crash in one of them would keep the others from stopping the robot.
        for pid in find_processes(ROBOT_PROCESS):
            os.kill(pid, signal.SIGKILL)

        def ends():
            return [line for line in Path(bridge_log).read_text(encoding="utf-8", errors="replace").splitlines() if BRIDGE_LOG_NAME in line and "process has " in line]

        self.wait_until(ends, 20)
        self.check("ends the bridge without a crash once the robot is gone", len(ends()) == 1 and "process has finished cleanly" in ends()[0], " ".join(ends())[:200])


def find_processes(name):
    """Find the processes whose command line holds a text."""
    return [int(path.parent.name) for path in Path("/proc").glob("[0-9]*/cmdline") if name in path.read_bytes()]


def spin(node):
    """Answer the callbacks of the node until ROS shuts down."""
    with contextlib.suppress(ExternalShutdownException):
        rclpy.spin(node)


def main():
    parser = argparse.ArgumentParser(description="Check the bridge of the Kachaka and the example behavior against the simulated robot.")
    parser.add_argument("--bridge-log", required=True, help="File that takes the output of the launch file of the bridge.")
    parser.add_argument("--behavior-log", default="/dev/null", help="File that takes the output of the behavior.")
    arguments = parser.parse_args()

    rclpy.init()
    checker = Checker()
    spinner = threading.Thread(target=spin, args=(checker.node,), daemon=True)
    spinner.start()
    if checker.check_topics():
        checker.check_commands()
        checker.check_manual_control()
        checker.check_cancel()
        checker.check_silence()
        with open(arguments.behavior_log, "a", encoding="utf-8") as log_file:
            checker.check_behavior(log_file)
            checker.check_state()
        checker.check_bridge_end(arguments.bridge_log)
    print(f"The check of the simulated Kachaka {'failed' if checker.failures else 'passed'}.", flush=True)
    # End the thread of the node before the proxies of FlexBE go, since the process crashes when one of them goes while the thread still waits on it.
    rclpy.try_shutdown()
    spinner.join(10)
    with contextlib.suppress(Exception):
        shutdown_proxies()
    return 1 if checker.failures else 0


if __name__ == "__main__":
    sys.exit(main())
