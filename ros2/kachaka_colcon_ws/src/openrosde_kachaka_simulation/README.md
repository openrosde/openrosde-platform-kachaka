# openrosde_kachaka_simulation

The `openrosde_kachaka_simulation` package provides a simulated Preferred Robotics Kachaka, which answers the bridge of the platform `kachaka-ros2` in place of a robot, since its maker publishes no simulation.

- Maintainer: Lotfi El Hafi ([lotfi@coarobo.com](mailto:lotfi@coarobo.com)).
- Author: Lotfi El Hafi ([lotfi@coarobo.com](mailto:lotfi@coarobo.com)).

## Usage

`kachaka_bringup_default_simulation.launch.xml` of `openrosde_kachaka_launch` starts it with the bridge:

```shell
ros2 launch openrosde_kachaka_launch kachaka_bringup_default_simulation.launch.xml
```

`simulated_kachaka.py` serves the gRPC protocol of the robot on `127.0.0.1:26400`, which only this machine reaches:

| Argument                  | Description                                                                  |
| ------------------------- | ---------------------------------------------------------------------------- |
| `--address <host:port>`   | Address to listen on, `127.0.0.1:26400` by default                           |
| `--speed-factor <factor>` | Factor on the speed of the commands, `1.0` by default, such as `3.0` in a CI |

## Simulated Robot

- It stands on its charger at the origin of a room of 6 m by 5 m with two pillars, whose map it serves.
- It knows the locations `home`, `L01`, `L02`, and `S01_home`, and the shelf `S01`.
- It drives in straight lines and avoids nothing, so it tests an application and never a path.
- Its laser measures the walls and the pillars, and its cameras show a test picture.
- It speaks into its log.

The build generates its Python code from the protocol of the Git submodule `kachaka-api`, the same one as that of the bridge.
