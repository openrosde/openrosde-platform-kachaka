# General guidelines and recommendations for writing 'Dockerfile':
# https://docs.docker.com/engine/userguide/eng-image/dockerfile_best-practices/

################################################################################

# Inherit from the OpenRoSDE base image of ROS 2 which provides all common tools.
ARG OPENROSDE_BASE_IMAGE=ghcr.io/openrosde/openrosde-base-ros2:main
FROM ${OPENROSDE_BASE_IMAGE}

################################################################################

# Install the Kachaka robot ROS 2 dependencies.
# https://github.com/pf-robotics/kachaka-api/blob/main/docs/ROS2.md

# Gather the libraries of the gRPC protocol of the robot, with the generators of its C++ code for the bridge and of its Python code for the simulated robot.
RUN apt-get update && apt-get install -y --no-install-recommends \
  libgrpc++-dev \
  libprotobuf-dev \
  protobuf-compiler \
  protobuf-compiler-grpc \
  python3-grpcio \
  python3-protobuf \
  && apt-get clean && rm -rf /var/lib/apt/lists/*

# Gather the ROS 2 dependencies of the bridge, whose packages the colcon workspace of the platform builds from the Git submodule 'ros2/kachaka_colcon_ws/src/kachaka-api', since the ROS 2 repositories do not release them.
# The robot plans its own paths and builds its own map, so the platform installs no navigation.
RUN apt-get update && apt-get install -y --no-install-recommends \
  ros-lyrical-camera-info-manager \
  ros-lyrical-compressed-depth-image-transport \
  ros-lyrical-compressed-image-transport \
  ros-lyrical-cv-bridge \
  && apt-get clean && rm -rf /var/lib/apt/lists/*

################################################################################

# Set the platform identifier as an environment variable.
ARG OPENROSDE_ROBOT_PLATFORM=kachaka-ros2
ENV OPENROSDE_ROBOT_PLATFORM=${OPENROSDE_ROBOT_PLATFORM}

# Pass variables for version traceability.
ARG OPENROSDE_DOCKERFILE_COMMIT_SHORT_SHA
ENV OPENROSDE_DOCKER_IMAGE_VERSION=${OPENROSDE_DOCKERFILE_COMMIT_SHORT_SHA}
