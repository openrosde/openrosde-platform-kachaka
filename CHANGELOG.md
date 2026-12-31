# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/2.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- The platform `kachaka-ros2` runs the Preferred Robotics Kachaka on ROS 2 Lyrical, with a simulated robot, the bridge of its maker, and a state of FlexBE that sends its commands, and stays experimental, since no real robot has run it (openrosde/openrosde#24).
- The bridge stops the robot when it ends, handles one command at a time, and sends a cancel again until the robot has stopped (#2).

[Unreleased]: https://github.com/openrosde/openrosde-platform-kachaka/commits/dev
