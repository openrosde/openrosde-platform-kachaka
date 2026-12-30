#!/bin/bash

# This script waits until a Kachaka answers on the port of its API, since the bridge must start after the robot, as its nodes read the robot once when they start.
# It only opens and closes a connection, so it sends nothing to the robot.
#
# Usage: ros2 run openrosde_kachaka_launch wait-for-robot.bash <host> <port> [timeout]
#
# <host>:    Host name or IP address of the robot, such as 'kachaka-<serial-number>.local'.
# <port>:    Port of the API of the robot, '26400' on a Kachaka.
# [timeout]: Seconds to wait.
#            Default value is '60'.

################################################################################

# Read the address of the robot.
OPENROSDE_KACHAKA_HOST="$1"
OPENROSDE_KACHAKA_PORT="$2"
OPENROSDE_KACHAKA_TIMEOUT="$3"
if [ -z "${OPENROSDE_KACHAKA_TIMEOUT}" ]; then
  OPENROSDE_KACHAKA_TIMEOUT=60
fi
if [ -z "${OPENROSDE_KACHAKA_HOST}" ] || [ -z "${OPENROSDE_KACHAKA_PORT}" ]; then
  echo "Error: No address of the Kachaka is set, so set 'OPENROSDE_ROBOT_HOSTNAME' in '.env.custom' to 'kachaka-<serial-number>.local' or to its IP address, then start the container again."
  exit 2
fi

################################################################################

# Try to connect once per second, for two seconds at most each time.
echo "Waiting for the Kachaka at '${OPENROSDE_KACHAKA_HOST}:${OPENROSDE_KACHAKA_PORT}'..."
OPENROSDE_KACHAKA_DEADLINE=$((SECONDS + OPENROSDE_KACHAKA_TIMEOUT))
while [ "${SECONDS}" -lt "${OPENROSDE_KACHAKA_DEADLINE}" ]; do
  if timeout 2 bash -c 'exec 3<> "/dev/tcp/$1/$2"' _ "${OPENROSDE_KACHAKA_HOST}" "${OPENROSDE_KACHAKA_PORT}" > /dev/null 2>&1; then
    echo "The Kachaka answers at '${OPENROSDE_KACHAKA_HOST}:${OPENROSDE_KACHAKA_PORT}'."
    exit 0
  fi
  sleep 1
done
echo "Error: No Kachaka answers at '${OPENROSDE_KACHAKA_HOST}:${OPENROSDE_KACHAKA_PORT}' after ${OPENROSDE_KACHAKA_TIMEOUT} seconds, so check that the robot is on, that its API is enabled in the Kachaka app, and that this machine is on its network."
exit 1
