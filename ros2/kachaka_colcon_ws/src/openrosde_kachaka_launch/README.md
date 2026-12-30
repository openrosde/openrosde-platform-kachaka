# openrosde_kachaka_launch

The `openrosde_kachaka_launch` package provides launch files for the Preferred Robotics Kachaka platform on ROS 2, `kachaka-ros2`.

- Maintainer: Lotfi El Hafi ([lotfi@coarobo.com](mailto:lotfi@coarobo.com)).
- Author: Lotfi El Hafi ([lotfi@coarobo.com](mailto:lotfi@coarobo.com)).

## Simulated Robot

Recommended startup order:

```shell
ros2 launch openrosde_kachaka_launch kachaka_bringup_default_simulation.launch.xml
ros2 launch openrosde_kachaka_launch kachaka_rviz_default_simulation.launch.xml
```

To start the same stack in the `tmux` session of the platform:

```shell
bash ./RUN-TMUX-SESSION.bash #[docker-project] default-simulation
```

## Real Robot

Set `OPENROSDE_ROBOT_HOSTNAME` in `.env.custom` first, then start the container again:

```shell
ros2 launch openrosde_kachaka_launch kachaka_bringup_default_realworld.launch.xml
ros2 launch openrosde_kachaka_launch kachaka_rviz_default_realworld.launch.xml
```

## Launch Files

| Launch File                                     | Description                                                                                        |
| ----------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| `kachaka_bringup_default_simulation.launch.xml` | Simulated Kachaka on this machine and the bridge, with `speed_factor:=3.0` for a faster robot      |
| `kachaka_bringup_default_realworld.launch.xml`  | Bridge to the real robot, with `host:=<robot-ip>` for another address than the one of the settings |
| `kachaka_bridge_default.launch.py`              | Bridge alone, which both bringups start once the robot answers                                     |
| `kachaka_rviz_default_simulation.launch.xml`    | RViz visualization, whose tool `2D Goal Pose` drives the simulated robot                           |
| `kachaka_rviz_default_realworld.launch.xml`     | RViz visualization (real robot), whose tools move nothing                                          |
