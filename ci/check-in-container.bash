#!/bin/bash

# This script runs the checks of the Kachaka platform inside the container of a setup, as part of the CI of OpenRoSDE.
# 'ci/run-extension-checks.bash' of the core runs it once the workspaces of the setup are built and sourced, in the container that 'ci/test-ros-workspaces.bash' disconnected from every network.
#
# Usage: bash ./ci/check-in-container.bash <robot-setup>
#
# <robot-setup>: The setup that the CI tests, which activates this repository, such as 'kachaka-ros2'.

################################################################################

# Check the bridge and the behavior against the simulated robot.
bash "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/check-simulated-robot.bash"
