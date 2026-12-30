cmake_minimum_required(VERSION 3.10)
project(openrosde_kachaka_simulation)

find_package(ament_cmake REQUIRED)

# Generate the Python code of the protocol of the robot from the Git submodule 'kachaka-api' beside this package, so that the simulated robot and the bridge speak the same version.
find_program(PROTOC_EXECUTABLE protoc)
find_program(GRPC_PYTHON_PLUGIN_EXECUTABLE grpc_python_plugin)
if(NOT PROTOC_EXECUTABLE OR NOT GRPC_PYTHON_PLUGIN_EXECUTABLE)
  message(FATAL_ERROR "'protoc' or 'grpc_python_plugin' is missing, which the packages 'protobuf-compiler' and 'protobuf-compiler-grpc' install.")
endif()
get_filename_component(KACHAKA_PROTOS_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../kachaka-api/protos" ABSOLUTE)
set(KACHAKA_GENERATED_DIR "${CMAKE_CURRENT_BINARY_DIR}/generated")
file(MAKE_DIRECTORY "${KACHAKA_GENERATED_DIR}")
add_custom_command(
  OUTPUT "${KACHAKA_GENERATED_DIR}/kachaka_api_pb2.py" "${KACHAKA_GENERATED_DIR}/kachaka_api_pb2_grpc.py"
  COMMAND "${PROTOC_EXECUTABLE}" "--proto_path=${KACHAKA_PROTOS_DIR}" "--python_out=${KACHAKA_GENERATED_DIR}" "--grpc_python_out=${KACHAKA_GENERATED_DIR}" "--plugin=protoc-gen-grpc_python=${GRPC_PYTHON_PLUGIN_EXECUTABLE}" kachaka-api.proto
  DEPENDS "${KACHAKA_PROTOS_DIR}/kachaka-api.proto"
  VERBATIM
)
add_custom_target(generate_protocol ALL
  DEPENDS "${KACHAKA_GENERATED_DIR}/kachaka_api_pb2.py" "${KACHAKA_GENERATED_DIR}/kachaka_api_pb2_grpc.py"
)

# Install the simulated robot, with the generated code beside it.
install(PROGRAMS scripts/simulated_kachaka.py
  DESTINATION lib/${PROJECT_NAME}
)
install(DIRECTORY "${KACHAKA_GENERATED_DIR}/"
  DESTINATION lib/${PROJECT_NAME}/generated
)

ament_package()
