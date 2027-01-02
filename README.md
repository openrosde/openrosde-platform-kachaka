<p align="center">
  <a href="https://openrosde.org/">
    <img src="https://raw.githubusercontent.com/openrosde/.github/main/profile/assets/robots/kachaka.svg" alt="Silhouette of the Kachaka" width="192" height="192">
  </a>
</p>

# OpenRoSDE Platform Kachaka

The Preferred Robotics Kachaka platform of [OpenRoSDE](https://github.com/openrosde/openrosde), read "Open Robotic SDE", the open-source Software Development Environment for collaborative robotics research maintained by [Coarobo GK](https://coarobo.com/): `kachaka-ros2` on ROS 2 Lyrical.
It is an extension that OpenRoSDE finds by name once it is cloned into `extensions/openrosde-platform-kachaka/` of the core.

[![Test with OpenRoSDE](https://github.com/openrosde/openrosde-platform-kachaka/actions/workflows/test-with-openrosde.yml/badge.svg?branch=main)](https://github.com/openrosde/openrosde-platform-kachaka/actions/workflows/test-with-openrosde.yml)
[![ROS 2 Lyrical](https://img.shields.io/badge/ROS_2_Lyrical-Framework-blue?logo=ros&logoColor=white)](https://docs.ros.org/en/lyrical/)
[![Docker](https://img.shields.io/badge/Docker-Image-blue?logo=docker&logoColor=white)](https://www.docker.com/)
[![OpenRoSDE](https://img.shields.io/badge/OpenRoSDE-Platform-blue)](https://github.com/openrosde/openrosde)

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-green)](LICENSE)

> [!WARNING]
> **This platform is experimental: it was never tested on a real Kachaka, only with its simulated robot.**
> Keep a person beside the real one for its first motions.

## 🤖 Robot Platform

| Platform       | Robot                                               | ROS           | Documentation                                                                |
| -------------- | --------------------------------------------------- | ------------- | ---------------------------------------------------------------------------- |
| `kachaka-ros2` | [Preferred Robotics Kachaka](https://kachaka.life/) | ROS 2 Lyrical | [docs/robot-platforms/kachaka-ros2.md](docs/robot-platforms/kachaka-ros2.md) |

The layout `default-simulation` runs a simulated robot on the development machine alone, and `default-realworld` connects to a real Kachaka over its network API.

## 🚀 Quick Start

1. Clone and set up the core of OpenRoSDE on the Ubuntu development machine, as its [Quick Start](https://github.com/openrosde/openrosde#-quick-start) describes:

    ```shell
    git clone https://github.com/openrosde/openrosde.git && cd openrosde/
    bash ./SETUP-DEVEL-MACHINE.bash
    ```

    Reboot the machine, or log out and in again, so that your account may use Docker, then go back into `openrosde/`.

2. Clone this platform into `extensions/` of the core:

    ```shell
    git clone https://github.com/openrosde/openrosde-platform-kachaka.git extensions/openrosde-platform-kachaka
    ```

3. Switch to the platform, which also clones the bridge of Preferred Robotics and applies its patches:

    ```shell
    bash ./SWITCH-ROBOT-PLATFORM.bash kachaka-ros2
    ```

4. Build the Docker images, then run the container:

    ```shell
    bash ./BUILD-DOCKER-IMAGE.bash
    bash ./RUN-DOCKER-CONTAINER.bash
    ```

5. Inside the container, build the colcon workspaces:

    ```shell
    openrosde-initialize-new-container
    ```

6. Exit the container (`Ctrl+d`) and open the `tmux` session of the simulated robot:

    ```shell
    bash ./RUN-TMUX-SESSION.bash
    ```

The core needs no change to find the platform, since `bash ./SWITCH-ROBOT-PLATFORM.bash` lists every platform of the cloned extensions.
Update the platform with `git -C extensions/openrosde-platform-kachaka pull`, then `bash ./scripts/update-git-submodules.bash`.

## 📁 Directory Structure

| Path                                              | Content                                                                                                                                                                                          |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `env/kachaka-ros2.env`                            | Default setup of the platform, which `bash ./SWITCH-ROBOT-PLATFORM.bash kachaka-ros2` copies to `.env.custom` of the core.                                                                       |
| `docker/kachaka-ros2-devel/Dockerfile`            | Platform image `kachaka-ros2-devel`, built on the image `openrosde-base-ros2` of the core.                                                                                                       |
| `docker/docker-compose-kachaka-ros2.yaml`         | Docker Compose overlay of the platform.                                                                                                                                                          |
| `ros2/kachaka_colcon_ws/`                         | Colcon workspace with `openrosde_kachaka_launch`, `openrosde_kachaka_simulation`, `openrosde_kachaka_behaviors`, and the Git submodule `kachaka-api` of Preferred Robotics, pinned at `v3.18.1`. |
| `patches/ros2/kachaka_colcon_ws/src/kachaka-api/` | Patches of the bridge, one of which stops the robot on a cancel and when the bridge ends.                                                                                                        |
| `tmux/kachaka-ros2.panes`                         | Panes of the `tmux` sessions of the platform.                                                                                                                                                    |
| `ci/check-in-container.bash`                      | Check of the bridge and of the example behavior against the simulated robot, through `ci/check-simulated-robot.bash` and `ci/check-simulated-robot.py`.                                          |
| `ci/allowed-simulation-launches.txt`              | Launch file of the simulation that the check may start, which the CI of the core reads.                                                                                                          |
| `benchmark/`                                      | Settings of the robot for the [benchmark](https://github.com/openrosde/openrosde/blob/dev/docs/benchmark.md) of OpenRoSDE, whose simulation `ci/start-simulation.bash` starts.                   |
| `docs/robot-platforms/kachaka-ros2.md`            | Documentation of the platform.                                                                                                                                                                   |
| `.github/workflows/test-with-openrosde.yml`       | Workflow that tests this platform with the core of OpenRoSDE, as [Continuous Integration](#-continuous-integration) describes.                                                                   |
| `.gitmodules`                                     | Git submodule of the colcon workspace, which `bash ./scripts/update-git-submodules.bash` of the core clones.                                                                                     |
| `LICENSE`                                         | Text of the Apache License 2.0.                                                                                                                                                                  |
| `NOTICE`                                          | Notices of third-party software.                                                                                                                                                                 |

The layout is the one of the core, which the [Extensions](https://github.com/openrosde/openrosde/blob/dev/docs/extensions.md) guide of OpenRoSDE describes.

## 📖 Documentation

| Document                                                                                            | Description                                                                         |
| --------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| [Robot Platforms / Kachaka on ROS 2](docs/robot-platforms/kachaka-ros2.md)                          | Preferred Robotics Kachaka on ROS 2 Lyrical: bridge, simulation, real robot, and CI |
| [`openrosde_kachaka_launch`](ros2/kachaka_colcon_ws/src/openrosde_kachaka_launch/README.md)         | Launch files of the platform                                                        |
| [`openrosde_kachaka_simulation`](ros2/kachaka_colcon_ws/src/openrosde_kachaka_simulation/README.md) | Simulated Kachaka, which answers the bridge without a robot                         |
| [`openrosde_kachaka_behaviors`](ros2/kachaka_colcon_ws/src/openrosde_kachaka_behaviors/README.md)   | FlexBE states and behaviors of the platform                                         |
| [ROS 2](https://github.com/openrosde/openrosde/blob/dev/docs/ros2.md)                               | How OpenRoSDE runs a platform on ROS 2 beside those on ROS 1                        |
| [Basic Usage](https://github.com/openrosde/openrosde/blob/dev/docs/basic-usage.md)                  | Full setup guide of the core of OpenRoSDE                                           |
| [Extensions](https://github.com/openrosde/openrosde/blob/dev/docs/extensions.md)                    | How OpenRoSDE finds the files of a cloned extension and tests it                    |

## 🧪 Continuous Integration

`.github/workflows/test-with-openrosde.yml` runs on every push to `dev` or `main`, on every pull request, and by hand (`workflow_dispatch`).
It calls the reusable workflow `extension.yml` of the core, `openrosde/openrosde/.github/workflows/extension.yml@dev` with `core-ref: dev`, which publishes nothing:

- It checks out the core on `dev`, then the commit under test into `extensions/`, so that a pull request from a fork is tested too.
- It builds the image of the platform on the base image of the core for ROS 2, then builds the colcon workspace in it.
- It checks every launch entry point of the panes and the robot model.
- It runs `ci/check-in-container.bash` in a container with no network, which starts the simulated robot and its bridge, then checks the topics, the commands, a cancel, and the example behavior.
- It also checks that no script of the CI can move a real robot.

The workflow cannot pass before `dev` of the core supports platforms on ROS 2, which the pull request of the [Quick Start](#-quick-start) brings.

## 🔗 External Resources

- OpenRoSDE: [https://github.com/openrosde/openrosde](https://github.com/openrosde/openrosde)
- OpenRoSDE website: [https://openrosde.org/](https://openrosde.org/)
- Coarobo GK: [https://coarobo.com/](https://coarobo.com/)
- Preferred Robotics Kachaka: [https://kachaka.life/](https://kachaka.life/)
- Kachaka API, with the bridge to ROS 2: [https://github.com/pf-robotics/kachaka-api](https://github.com/pf-robotics/kachaka-api)

## 🐛 Reporting Issues

Please report any issue of this platform using the GitHub issue tracker: [https://github.com/openrosde/openrosde-platform-kachaka/issues](https://github.com/openrosde/openrosde-platform-kachaka/issues).
Report any issue of the scripts, the images, or the CI of OpenRoSDE in the issue tracker of the core: [https://github.com/openrosde/openrosde/issues](https://github.com/openrosde/openrosde/issues).

## 🤝 Contributing

- This repository uses explicit commit messages following the [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) specification.
- Open pull requests into `dev`, where the workflow of [Continuous Integration](#-continuous-integration) tests them with the core.
- [`AGENTS.md`](AGENTS.md) holds the rules of this repository, for people and AI agents alike.
- This repository follows the conventions of the core, which [https://github.com/openrosde/openrosde/blob/dev/AGENTS.md](https://github.com/openrosde/openrosde/blob/dev/AGENTS.md) and [https://github.com/openrosde/openrosde/blob/dev/CONTRIBUTING.md](https://github.com/openrosde/openrosde/blob/dev/CONTRIBUTING.md) describe.
- The contributing guide of the organization applies to this repository, which has none of its own: [https://github.com/openrosde/.github/blob/main/CONTRIBUTING.md](https://github.com/openrosde/.github/blob/main/CONTRIBUTING.md).
- Report a security vulnerability privately, as the security policy of the organization describes: [https://github.com/openrosde/.github/blob/main/SECURITY.md](https://github.com/openrosde/.github/blob/main/SECURITY.md).

## 👥 Authors & Acknowledgment

OpenRoSDE is maintained by [Coarobo GK](https://coarobo.com/).
Its maintainers, authors, and contributors are listed in the README of the core: [https://github.com/openrosde/openrosde#-authors--acknowledgment](https://github.com/openrosde/openrosde#-authors--acknowledgment).
The bridge to ROS 2 is the work of Preferred Robotics, Inc.
Kachaka is a product of Preferred Robotics, Inc., which neither endorses nor maintains this repository.

## ⚖️ License

```
Copyright 2026 Coarobo GK

Licensed under the Apache License, Version 2.0
```

See [`LICENSE`](LICENSE) for the license, and [`NOTICE`](NOTICE) for the notices of third-party software.

## 📜 Third-Party Software

This repository holds no third-party code apart from the lines that its patches quote, and points to the sources of `kachaka-api` as a Git submodule.
The image `kachaka-ros2-devel` and the workspace bring the third-party software below, each under its own license, as [`NOTICE`](NOTICE) records.

| Component                                                               | Source                                                                                                  | License                                                                            |
| ----------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| `kachaka-api` of Preferred Robotics at `v3.18.1`                        | Git submodule `ros2/kachaka_colcon_ws/src/kachaka-api`, from https://github.com/pf-robotics/kachaka-api | [Apache-2.0](https://spdx.org/licenses/Apache-2.0.html) (Preferred Robotics, Inc.) |
| gRPC                                                                    | Debian packages of the image `kachaka-ros2-devel`, from https://github.com/grpc/grpc                    | [Apache-2.0](https://spdx.org/licenses/Apache-2.0.html)                            |
| Protocol Buffers                                                        | Debian packages of the image `kachaka-ros2-devel`, from https://github.com/protocolbuffers/protobuf     | [BSD-3-Clause](https://spdx.org/licenses/BSD-3-Clause.html)                        |
| ROS 2 Lyrical and the other packages of the image `openrosde-base-ros2` | The core of OpenRoSDE, https://github.com/openrosde/openrosde                                           | Per upstream, such as BSD, Apache-2.0, or MIT                                      |
