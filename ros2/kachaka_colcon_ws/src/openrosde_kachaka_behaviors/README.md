# openrosde_kachaka_behaviors

The `openrosde_kachaka_behaviors` directory contains the FlexBE packages for the Preferred Robotics Kachaka platform on ROS 2.

- Maintainer: Lotfi El Hafi ([lotfi@coarobo.com](mailto:lotfi@coarobo.com)).
- Author: Lotfi El Hafi ([lotfi@coarobo.com](mailto:lotfi@coarobo.com)).

## Usage

Start the FlexBE behavior engine and WebUI:

```shell
ros2 launch openrosde_launch flexbe_webui_default.launch.xml
```

The behavior moves the robot through the bridge, so start the bringup first.

## States

| State                 | Description                                                                                                                                                                                                                                        |
| --------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `KachakaCommandState` | Gives the robot one command, `move_to_location`, `move_to_pose`, `return_home`, `dock_shelf`, `undock_shelf`, `move_shelf`, `return_shelf`, or `speak`, waits until it is done, and cancels it when the state ends before, with an operator's stop |

## Behaviors

| Behavior                   | Description                                                                     |
| -------------------------- | ------------------------------------------------------------------------------- |
| `Kachaka Example Behavior` | Example that moves to a location of the map, speaks, and returns to the charger |

## External Resources

- FlexBE Behavior Engine: [https://github.com/FlexBE/flexbe_behavior_engine](https://github.com/FlexBE/flexbe_behavior_engine)
- FlexBE WebUI: [https://github.com/FlexBE/flexbe_webui](https://github.com/FlexBE/flexbe_webui)
