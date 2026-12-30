#!/bin/bash

# This script checks the bridge of the Kachaka and the example behavior against the simulated robot of the platform, as part of the CI of OpenRoSDE.
# It starts 'kachaka_bringup_default_simulation.launch.xml' of 'openrosde_kachaka_launch', then 'ci/check-simulated-robot.py', which checks the topics, the commands, the manual control, and the cancel, then the behavior engine of FlexBE with the example behavior.
# It starts nothing in a container with a network interface other than the loopback that is up, so that only the simulated robot can move, as in the container of the CI, which is disconnected from every network before any check runs.
# 'ci/check-no-motion.bash' of the core allows its launch file, since 'ci/allowed-simulation-launches.txt' names it.
#
# Usage: bash ./ci/check-simulated-robot.bash

################################################################################

# Resolve the folder of the checks, and name the logs of the bridge and of the behavior.
OPENROSDE_KACHAKA_CI_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OPENROSDE_KACHAKA_LAUNCH_LOG_FILE="$(mktemp /tmp/openrosde-kachaka-bridge-XXXXXX.log)"
OPENROSDE_KACHAKA_BEHAVIOR_LOG_FILE="$(mktemp /tmp/openrosde-kachaka-behavior-XXXXXX.log)"
OPENROSDE_KACHAKA_STARTED_PIDS=()

# Refuse to start any node while a network interface other than the loopback is up, whose flags carry 'IFF_UP' (0x1).
# An entry of '/sys/class/net/' without flags, such as 'bonding_masters', is no interface.
for OPENROSDE_KACHAKA_NETWORK_INTERFACE_DIR in /sys/class/net/*; do
  OPENROSDE_KACHAKA_NETWORK_INTERFACE="$(basename "${OPENROSDE_KACHAKA_NETWORK_INTERFACE_DIR}")"
  if [ "${OPENROSDE_KACHAKA_NETWORK_INTERFACE}" = "lo" ] || [ ! -f "${OPENROSDE_KACHAKA_NETWORK_INTERFACE_DIR}/flags" ]; then
    continue
  fi
  if (( $(cat "${OPENROSDE_KACHAKA_NETWORK_INTERFACE_DIR}/flags") & 0x1 )); then
    echo "Error: The network interface '${OPENROSDE_KACHAKA_NETWORK_INTERFACE}' is up, so this check starts no node: run it in a container without network, as the CI does."
    exit 1
  fi
done

################################################################################

# Keep the discovery of ROS 2 on the loopback, in a domain of its own, apart from the nodes that an earlier check of the job left.
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export ROS_DOMAIN_ID=77
export PYTHONUNBUFFERED=1
unset ROS_STATIC_PEERS

# Print the end of the logs when the check failed, before the shutdown fills them, then stop everything this script started, process group after process group.
function openrosde-kachaka-stop-started-processes () {
  local OPENROSDE_KACHAKA_CHECK_EXIT_CODE=$?
  local OPENROSDE_KACHAKA_STARTED_PID OPENROSDE_KACHAKA_WAITED_SECONDS
  if [ "${OPENROSDE_KACHAKA_CHECK_EXIT_CODE}" -ne 0 ]; then
    echo "End of the log of 'kachaka_bringup_default_simulation.launch.xml':"
    tail -n 60 "${OPENROSDE_KACHAKA_LAUNCH_LOG_FILE}"
    echo "End of the log of the behavior:"
    tail -n 60 "${OPENROSDE_KACHAKA_BEHAVIOR_LOG_FILE}"
  fi
  for OPENROSDE_KACHAKA_STARTED_PID in "${OPENROSDE_KACHAKA_STARTED_PIDS[@]}"; do
    kill -INT -- "-${OPENROSDE_KACHAKA_STARTED_PID}" > /dev/null 2>&1
    for OPENROSDE_KACHAKA_WAITED_SECONDS in $(seq 1 15); do
      kill -0 -- "-${OPENROSDE_KACHAKA_STARTED_PID}" > /dev/null 2>&1 || break
      sleep 1
    done
    kill -KILL -- "-${OPENROSDE_KACHAKA_STARTED_PID}" > /dev/null 2>&1
  done
  rm -f "${OPENROSDE_KACHAKA_LAUNCH_LOG_FILE}" "${OPENROSDE_KACHAKA_BEHAVIOR_LOG_FILE}"
  exit "${OPENROSDE_KACHAKA_CHECK_EXIT_CODE}"
}
trap openrosde-kachaka-stop-started-processes EXIT

################################################################################

# Start the simulated robot and the bridge in a process group of their own, three times faster than the real robot, then run the client.
echo "Starting the simulated Kachaka and its bridge, with no network..."
setsid ros2 launch openrosde_kachaka_launch kachaka_bringup_default_simulation.launch.xml speed_factor:=3.0 < /dev/null > "${OPENROSDE_KACHAKA_LAUNCH_LOG_FILE}" 2>&1 &
OPENROSDE_KACHAKA_STARTED_PIDS+=($!)
timeout 300 python3 "${OPENROSDE_KACHAKA_CI_DIR}/check-simulated-robot.py" --bridge-log "${OPENROSDE_KACHAKA_LAUNCH_LOG_FILE}" --behavior-log "${OPENROSDE_KACHAKA_BEHAVIOR_LOG_FILE}"
