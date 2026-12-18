cmake_minimum_required(VERSION 3.22)
project(papouch_ros_idl)

# Dependencies
find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(std_msgs REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/ReadIO.msg"
  "srv/ReadInputs.srv"
  "srv/WriteIO.srv"
  DEPENDENCIES std_msgs
)

ament_export_dependencies(rosidl_default_runtime)
ament_package()
