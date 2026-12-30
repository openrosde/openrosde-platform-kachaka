"""
Start the bridge between a Kachaka and ROS 2, once the robot answers.

The nodes of the bridge read the robot once when they start, and one that cannot reach it never tries again, so the launch file waits for the robot first and stops when it does not answer.
Upstream default: 'launch/grpc_ros2_bridge.launch.xml' of 'kachaka_grpc_ros2_bridge'.
https://github.com/pf-robotics/kachaka-api
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, EmitEvent, ExecuteProcess, IncludeLaunchDescription, RegisterEventHandler
from launch.event_handlers import OnProcessExit
from launch.events import Shutdown
from launch.launch_description_sources import AnyLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.substitutions import FindPackagePrefix, FindPackageShare


def generate_launch_description():
    host = LaunchConfiguration('host')
    port = LaunchConfiguration('port')

    wait_for_robot = ExecuteProcess(
        cmd=[PathJoinSubstitution([FindPackagePrefix('openrosde_kachaka_launch'), 'lib', 'openrosde_kachaka_launch', 'wait-for-robot.bash']), host, port, LaunchConfiguration('timeout')],
        name='wait_for_robot',
        output='screen',
    )

    # The frames keep their plain names, such as 'map' and 'base_link', as those of every platform, where upstream takes a prefix from the variable 'FRAME_PREFIX'.
    bridge = IncludeLaunchDescription(
        AnyLaunchDescriptionSource(PathJoinSubstitution([FindPackageShare('kachaka_grpc_ros2_bridge'), 'launch', 'grpc_ros2_bridge.launch.xml'])),
        launch_arguments={'namespace': LaunchConfiguration('namespace'), 'frame_prefix': '', 'server_uri': [host, ':', port]}.items(),
    )

    def start_bridge(event, context):
        if event.returncode == 0:
            return [bridge]
        return [EmitEvent(event=Shutdown(reason='the Kachaka does not answer'))]

    return LaunchDescription([
        DeclareLaunchArgument('host', description='Host name or IP address of the robot.'),
        DeclareLaunchArgument('port', default_value='26400', description='Port of the API of the robot.'),
        DeclareLaunchArgument('timeout', default_value='60', description='Seconds to wait for the robot.'),
        DeclareLaunchArgument('namespace', default_value='kachaka', description='Namespace of the nodes and the topics of the bridge.'),
        RegisterEventHandler(OnProcessExit(target_action=wait_for_robot, on_exit=start_bridge)),
        wait_for_robot,
    ])
