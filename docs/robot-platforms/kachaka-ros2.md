# Preferred Robotics Kachaka on ROS 2

Platform-specific documentation for the [Preferred Robotics Kachaka](https://kachaka.life/) on ROS 2 Lyrical Luth within OpenRoSDE.
The Kachaka is a small mobile robot that carries shelves, plans its own paths on its own map, and runs no ROS, so a bridge on the development machine connects it to ROS 2 over its network API.

> [!WARNING]
> **This platform is experimental: it was never tested on a real Kachaka, and everything in this guide was only checked with the simulated robot.**

## 🔗 External Resources

- Kachaka: [https://kachaka.life/](https://kachaka.life/)
- Kachaka API, with the bridge to ROS 2: [https://github.com/pf-robotics/kachaka-api](https://github.com/pf-robotics/kachaka-api)
- Guide of the bridge (Japanese): [https://github.com/pf-robotics/kachaka-api/blob/main/docs/ROS2.md](https://github.com/pf-robotics/kachaka-api/blob/main/docs/ROS2.md)
- ROS 2 in OpenRoSDE: [https://github.com/openrosde/openrosde/blob/dev/docs/ros2.md](https://github.com/openrosde/openrosde/blob/dev/docs/ros2.md)

## ⚙️ Platform Configuration

Clone this platform into `extensions/` of the core of OpenRoSDE, then switch to the platform:

```shell
git clone https://github.com/openrosde/openrosde-platform-kachaka.git extensions/openrosde-platform-kachaka
bash ./SWITCH-ROBOT-PLATFORM.bash kachaka-ros2
```

For a real robot, set its host name or its IP address in `.env.custom`, which the template leaves empty:

```shell
OPENROSDE_ROBOT_HOSTNAME=kachaka-<serial-number>.local
```

| Item      | Value                                                                                                                                     |
| --------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| Image     | `kachaka-ros2-devel`, built from `docker/kachaka-ros2-devel/Dockerfile` on `openrosde-base-ros2`                                          |
| Workspace | `ros2/kachaka_colcon_ws/`, with `openrosde_kachaka_launch`, `openrosde_kachaka_simulation`, `openrosde_kachaka_behaviors`, and the bridge |
| Panes     | `tmux/kachaka-ros2.panes`, in the layouts `default-simulation` and `default-realworld`                                                    |
| Domain    | `OPENROSDE_ROS2_DOMAIN_ID=0`, which every machine of the session must share                                                               |

## 🌉 Robot Bridge

The workspace builds the bridge of Preferred Robotics from the Git submodule `kachaka-api`, pinned at `v3.18.1`, with five patches:

| Patch                                    | Effect                                                                                                            |
| ---------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| `0001-build-on-lyrical.patch`            | Builds on ROS 2 Lyrical, with `kachaka_interfaces/msg/Pose2D` in place of `geometry_msgs/msg/Pose2D`, now removed |
| `0002-cancel-running-commands.patch`     | Stops the robot on a cancel and when the bridge ends, never queues a command, and reports the real end of each    |
| `0003-generate-protocol-sources.patch`   | Generates the code of the protocol during the build, where upstream needs a Docker image of its own               |
| `0004-skip-demonstration-packages.patch` | Leaves the demonstrations of upstream out of the build                                                            |
| `0005-run-streams-in-parallel.patch`     | Runs each stream of the robot beside the others, so that none holds up another one or the end of the bridge       |

> [!WARNING]
> Without the second patch, the bridge of `v3.18.1` let the simulated robot drive on to its goal after a cancel, then crashed.
> Never replace the patched bridge with that of upstream in an application that relies on a cancel to stop the robot.

The patched bridge handles one command at a time:

- A command that arrives while another one runs is refused, since the robot would otherwise keep it and start it after a cancel.
- A command with `cancel_all: true` replaces the one that runs, as a pose from RViz does.
- A cancel stops the robot, also right after the command was sent.
- A robot that does not answer, such as one out of reach of the Wi-Fi, keeps its command open, and the bridge stops it as soon as it answers again when a cancel came meanwhile.
- A command stays open as long as the robot is silent, so an application that has to give up earlier needs a time limit of its own.
- `Ctrl+C` in the pane of the bringup stops the command that runs before the bridge ends.

> [!CAUTION]
> The robot carries out a command on its own, so it drives on to its goal when the bridge crashes, the development machine loses its power, or the network fails.
> Stop it then with the Kachaka app or with the power button of the robot.

The bridge publishes everything in the namespace `/kachaka`:

| Name                                                                      | Type                                                     | Content                                               |
| ------------------------------------------------------------------------- | -------------------------------------------------------- | ----------------------------------------------------- |
| `/kachaka/mapping/map`                                                    | `nav_msgs/msg/OccupancyGrid`                             | Map of the robot                                      |
| `/kachaka/layout/locations/list`                                          | `kachaka_interfaces/msg/LocationList`                    | Locations of the map, with their identifiers          |
| `/kachaka/layout/shelves/list`                                            | `kachaka_interfaces/msg/ShelfList`                       | Shelves, with their identifiers                       |
| `/kachaka/lidar/scan`                                                     | `sensor_msgs/msg/LaserScan`                              | Laser scan                                            |
| `/kachaka/odometry/odometry` and `/kachaka/wheel_odometry/wheel_odometry` | `nav_msgs/msg/Odometry`                                  | Odometry of the robot and of its wheels               |
| `/kachaka/imu/imu`                                                        | `sensor_msgs/msg/Imu`                                    | Inertial measurement unit                             |
| `/kachaka/front_camera/image_raw` and `/kachaka/back_camera/image_raw`    | `sensor_msgs/msg/Image`, with `/compressed`              | Color cameras                                         |
| `/kachaka/tof_camera/image_raw`                                           | `sensor_msgs/msg/Image`, with `/compressedDepth`         | Depth camera                                          |
| `/kachaka/object_detection/result`                                        | `kachaka_interfaces/msg/ObjectDetectionListStamped`      | Objects that the robot detects                        |
| `/kachaka/robot_info/battery_state` and `/kachaka/robot_info/version`     | `sensor_msgs/msg/BatteryState` and `std_msgs/msg/String` | Battery and software version                          |
| `/kachaka/kachaka_command/execute`                                        | Action `kachaka_interfaces/action/ExecKachakaCommand`    | **Moves the robot**: every command of the robot       |
| `/kachaka/manual_control/cmd_vel`                                         | `geometry_msgs/msg/Twist`                                | **Moves the robot**: velocity, from the first message |
| `/kachaka/goal_pose`                                                      | `geometry_msgs/msg/PoseStamped`                          | **Moves the robot**: pose to reach on the map         |

The robot plans its own path to a location or a pose, so the platform installs no Nav2.
The bridge publishes no angle of the wheels, so RViz marks `RobotModel` in red for the two frames of the wheels, while the rest of the robot stands where it should.

## 🧸 Simulated Robot

The maker of the Kachaka publishes no simulation, so the platform brings its own, `openrosde_kachaka_simulation`, a simulated robot without physics that answers the same bridge over the same protocol on this machine alone.
Open the `tmux` session of the simulated robot, whose panes start the bringup and RViz, each after you press `l`:

```shell
bash ./RUN-TMUX-SESSION.bash "${USER}" default-simulation
```

- Send the robot to a pose with the tool `2D Goal Pose` of RViz.
- Send it to a location with the action, which this command does for the simulated robot:

    ```shell
    ros2 action send_goal /kachaka/kachaka_command/execute kachaka_interfaces/action/ExecKachakaCommand "{kachaka_command: {command_type: 7, move_to_location_command_target_location_id: 'L01'}}"
    ```

> [!NOTE]
> The simulated robot drives in straight lines and avoids nothing, so it tests an application and never a path.
> The simulated robot ignores a velocity that arrives while a command runs, and nobody has tested what the real robot does then.

## 🤖 Real Robot

> [!WARNING]
> This platform was never tested on a real Kachaka, neither its motions nor the way it stops on a cancel.
> Stay beside the robot for its first motions, with the way clear and a hand near its power button.

> [!IMPORTANT]
> The bridge moves nothing by itself, but every program on the same domain can move the robot through the action and the two topics above, and the first velocity switches on the manual control of the robot by itself.

1. Enable the Kachaka API in the Kachaka app, on the page `Kachaka API` of the settings of the robot, which also shows its IP address.
2. Set `OPENROSDE_ROBOT_HOSTNAME` as [Platform Configuration](#️-platform-configuration) shows, then start the container again.
3. Open the `tmux` session of the real robot, and start the bringup, then RViz:

    ```shell
    bash ./RUN-TMUX-SESSION.bash "${USER}" default-realworld
    ```

The bringup waits up to a minute for the robot, since the nodes of the bridge read it once when they start, and one that loses it stops for good.
Restart the bringup after the robot was off or out of reach.

## 📋 Launch Files Reference

The [`openrosde_kachaka_launch`](../../ros2/kachaka_colcon_ws/src/openrosde_kachaka_launch/README.md) package lists the launch files of the platform.

## 🧪 FlexBE Behavior

The `openrosde_kachaka_flexbe_behaviors` package provides an example behavior that moves to the location `L01`, speaks, and returns to the charger, with `KachakaCommandState` of `openrosde_kachaka_flexbe_states`.

```shell
ros2 launch openrosde_launch flexbe_webui_default.launch.xml
```

Start the bringup, then load the `Kachaka Example Behavior` behavior in the WebUI and start it.
On another map, set its parameter `location` to the name of a location in the app of the robot, or to an identifier that `/kachaka/layout/locations/list` gives.
`KachakaCommandState` also sends the robot to a pose of its map, with the command `move_to_pose` and a target such as `1.0,-0.5,1.57`, in meters and radians.

> [!WARNING]
> The behavior moves the robot as soon as it starts, and it has only run with the simulated robot, so start it on the real one only with a person beside it.

## 🧪 Continuous Integration

- `ci/check-in-container.bash` runs `ci/check-simulated-robot.bash` in a container with no network, which starts the simulated robot and the bridge.
- `ci/check-simulated-robot.py` checks every topic, a move to a location and to a pose, an unknown location, the control by hand, a cancel, also right after a command, the refusal and the replacement of a command, a robot that is silent for some seconds, the example behavior, the stop of the robot when the bridge ends, and an end of the bridge without a crash.
- The workflow `test-with-openrosde.yml` also builds the workspace, checks the robot model through `rosbridge`, and resolves every launch entry point of the panes, with the files that it includes and the programs that it runs.
