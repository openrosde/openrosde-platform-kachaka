"""State that gives one command to a Kachaka and waits until the robot has done it."""

import math
import time

from action_msgs.msg import GoalStatus
from flexbe_core import EventState, Logger
from flexbe_core.proxy import ProxyActionClient, ProxySubscriberCached
from kachaka_interfaces.action import ExecKachakaCommand
from kachaka_interfaces.msg import KachakaCommand, LocationList
from rclpy.qos import DurabilityPolicy, QoSProfile

# Type of each command, with the fields of 'KachakaCommand' that take its target and its destination.
COMMANDS = {
    'move_to_location': (KachakaCommand.MOVE_TO_LOCATION_COMMAND, 'move_to_location_command_target_location_id', None),
    'move_to_pose': (KachakaCommand.MOVE_TO_POSE_COMMAND, 'move_to_pose_command', None),
    'return_home': (KachakaCommand.RETURN_HOME_COMMAND, None, None),
    'dock_shelf': (KachakaCommand.DOCK_SHELF_COMMAND, None, None),
    'undock_shelf': (KachakaCommand.UNDOCK_SHELF_COMMAND, 'undock_shelf_command_target_shelf_id', None),
    'move_shelf': (KachakaCommand.MOVE_SHELF_COMMAND, 'move_shelf_command_target_shelf_id', 'move_shelf_command_destination_location_id'),
    'return_shelf': (KachakaCommand.RETURN_SHELF_COMMAND, 'return_shelf_command_target_shelf_id', None),
    'speak': (KachakaCommand.SPEAK_COMMAND, 'speak_command_text', None),
}

# The bridge publishes the locations once, and again when somebody changes them in the app of the robot.
LOCATIONS_QOS = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)


def parse_pose(text):
    """Return the pose 'x,y,yaw' that a text gives, or raise a ValueError."""
    values = [float(value) for value in text.split(',')]
    if len(values) != 3 or not all(math.isfinite(value) for value in values):
        raise ValueError("'%s' is not a pose 'x,y,yaw'." % text)
    return values


class KachakaCommandState(EventState):
    """
    Give one command to a Kachaka and wait until the robot has done it.

    The state stops the command when it ends before the robot does, such as when an operator stops the behavior.
    The command replaces any other one that the robot still does, such as one from the app of the robot.

    -- command       string  Command of the robot: 'move_to_location', 'move_to_pose', 'return_home', 'dock_shelf', 'undock_shelf', 'move_shelf', 'return_shelf', or 'speak'.
    -- target        string  Location, as its name in the app of the robot or its identifier such as 'L01', or pose on the map as 'x,y,yaw' in meters and radians, or identifier of the shelf, such as 'S01', or text to say, and empty for a command that needs none.
    -- destination   string  Location that takes the shelf, as its name or its identifier, for 'move_shelf' alone.
    -- action_topic  string  Action of the bridge that takes the command.
    -- locations_topic  string  Topic of the bridge that lists the locations.

    <= done                  The robot has done the command.
    <= failed                The bridge is not available, or the robot refused the command or could not do it.
    """

    # Seconds to wait for the end of the command before this one, which takes a moment to cancel.
    PREVIOUS_COMMAND_TIMEOUT = 5.0
    # Seconds to wait for the names of the locations, after which a target counts as an identifier.
    LOCATIONS_TIMEOUT = 2.0

    def __init__(self, command, target='', destination='', action_topic='/kachaka/kachaka_command/execute', locations_topic='/kachaka/layout/locations/list'):
        super().__init__(outcomes=['done', 'failed'])
        if command not in COMMANDS:
            raise ValueError("The Kachaka has no command '%s', but it has %s." % (command, ', '.join("'%s'" % name for name in COMMANDS)))
        command_type, target_field, destination_field = COMMANDS[command]
        # The command replaces the one that the robot does, since the bridge refuses a command that would have to wait.
        self._goal = ExecKachakaCommand.Goal(cancel_all=True)
        self._goal.kachaka_command.command_type = command_type
        for field, value, name in ((target_field, target, 'target'), (destination_field, destination, 'destination')):
            if (field is None) != (value == ''):
                raise ValueError("The command '%s' %s a %s." % (command, 'needs' if field else 'takes no', name))
            if field == 'move_to_pose_command':
                for axis, number in zip(('x', 'y', 'yaw'), parse_pose(value)):
                    setattr(self._goal.kachaka_command, '%s_%s' % (field, axis), number)
            elif field:
                setattr(self._goal.kachaka_command, field, value)
        self._command = command
        self._action_topic = action_topic
        self._enter_time = 0.0
        self._is_sent = False
        self._client = ProxyActionClient({self._action_topic: ExecKachakaCommand})
        # The field of the command that takes a location, if any, and what the behavior wrote there.
        self._location_field = next((field for field in (target_field, destination_field) if field and field.endswith('_location_id')), None)
        self._location = getattr(self._goal.kachaka_command, self._location_field) if self._location_field else ''
        self._locations_topic = locations_topic
        if self._location_field:
            self._locations = ProxySubscriberCached({self._locations_topic: LocationList}, qos=LOCATIONS_QOS, inst_id=id(self))

    def on_enter(self, userdata):
        self._enter_time = time.monotonic()
        self._is_sent = False

    def execute(self, userdata):
        if not self._is_sent:
            return self._send_goal()
        if self._client.is_active(self._action_topic):
            return None
        if self._client.get_status(self._action_topic) == GoalStatus.STATUS_SUCCEEDED:
            return 'done'
        result = self._client.get_result(self._action_topic)
        reason = "%s (error %d)" % (result.message, result.error_code) if result else self._client.get_status_string(self._action_topic)
        Logger.logwarn("The Kachaka did not do the command '%s': %s" % (self._command, reason))
        return 'failed'

    def _send_goal(self):
        """Send the command to the bridge, and return the outcome of the state when that fails."""
        if self._client.is_active(self._action_topic) and time.monotonic() - self._enter_time < self.PREVIOUS_COMMAND_TIMEOUT:
            return None
        if self._location_field and not self._resolve_location():
            return None
        try:
            self._client.send_goal(self._action_topic, self._goal)
        except Exception as error:  # pylint: disable=broad-except
            Logger.logwarn("Could not send the command '%s' to '%s': %s" % (self._command, self._action_topic, error))
            return 'failed'
        self._is_sent = True
        return None

    def _resolve_location(self):
        """Write the identifier of the location in the command, and return whether that is done."""
        message = self._locations.get_last_msg(self._locations_topic)
        if message is None and time.monotonic() - self._enter_time < self.LOCATIONS_TIMEOUT:
            return False
        identifiers = [location.id for location in message.locations if location.name == self._location] if message else []
        if len(identifiers) > 1:
            Logger.logwarn("The Kachaka has %d locations named '%s', and the first one is taken." % (len(identifiers), self._location))
        # The robot refuses an identifier that it does not know.
        setattr(self._goal.kachaka_command, self._location_field, identifiers[0] if identifiers else self._location)
        return True

    def on_exit(self, userdata):
        self._cancel_goal()

    def on_pause(self):
        self._cancel_goal()

    def on_resume(self, userdata):
        self.on_enter(userdata)

    def on_stop(self):
        self._cancel_goal()

    def _cancel_goal(self):
        """Stop the robot when the state ends before the command does."""
        if self._is_sent and self._client.is_active(self._action_topic):
            self._client.cancel(self._action_topic)
        self._is_sent = False
