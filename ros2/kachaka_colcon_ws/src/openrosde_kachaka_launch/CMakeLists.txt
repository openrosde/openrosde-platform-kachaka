cmake_minimum_required(VERSION 3.10)
project(openrosde_kachaka_launch)

find_package(ament_cmake REQUIRED)

# Install the launch files.
install(DIRECTORY launch
  DESTINATION share/${PROJECT_NAME}
)

# Install the script that waits for the robot.
install(PROGRAMS scripts/wait-for-robot.bash
  DESTINATION lib/${PROJECT_NAME}
)

ament_package()
