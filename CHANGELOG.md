# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/2.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- The robot takes part in the benchmark of OpenRoSDE, which gives every robot the same missions in simulation, and the CI runs each mission once (#9).

## [4.0.0-beta.1] - 2026-12-31

The first version of the Kachaka, on ROS 2 alone.
It goes with the core 4.0 of OpenRoSDE.
It is a beta, since this version has never run on a real Kachaka, so keep a person beside the robot, with its emergency stop at hand, for its first motions.
When the network stalls, a speed command can reach the robot late, the last stop included (#3).
When the robot restarts, start its bridge again (#4).

### Added

- The platform `kachaka-ros2` runs the Preferred Robotics Kachaka on ROS 2 Lyrical, with a simulated robot, the bridge of its maker, and a state of FlexBE that sends its commands, and stays experimental, since no real robot has run it (openrosde/openrosde#24).
- The bridge stops the robot when it ends, handles one command at a time, and sends a cancel again until the robot has stopped (#2).

[Unreleased]: https://github.com/openrosde/openrosde-platform-kachaka/compare/v4.0.0-beta.1...dev
[4.0.0-beta.1]: https://github.com/openrosde/openrosde-platform-kachaka/releases/tag/v4.0.0-beta.1
