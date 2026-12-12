cmake_minimum_required(VERSION 3.8)
project(robot_info_msgs)

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/GameUserMsg.msg"
  "srv/GetUserScore.srv"
  "srv/SetGameDifficulty.srv"
)

# Reglas de ros1_bridge: robotinfo_msgs (ROS1) <-> robot_info_msgs (ROS2)
install(FILES mapping_rules.yaml DESTINATION share/${PROJECT_NAME})

ament_package()
