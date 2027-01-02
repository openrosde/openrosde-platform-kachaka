#!/bin/bash

################################################################################

# This script starts the simulated Kachaka on the loopback address, with its bridge, and ends with the simulation.
# The benchmark of the core starts it, each after 'openrosde-prepare-simulation' of the core has named the network of the simulation.
# It starts nothing in a container that has a network, so that only the simulated robot can move.
# 'ci/check-no-motion.bash' of the core allows the launch file, since 'ci/allowed-simulation-launches.txt' names it.
#
# Usage: bash ./ci/start-simulation.bash

################################################################################

# Refuse a container with a network.
source "${OPENROSDE_CONTAINER_ROOT_DIR}/ci/simulation-functions.bash" || exit 1
openrosde-refuse-network

# Replace this script with the simulation, so that a signal to one reaches the other.
exec ros2 launch openrosde_kachaka_launch kachaka_bringup_default_simulation.launch.xml
