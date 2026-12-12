cmake_minimum_required(VERSION 3.0.2)
project(robotinfo_msgs)

## Paquete de interfaces: mensaje GameUserMsg (Parte I) y servicios GetUserScore / SetGameDifficulty (Parte II)
find_package(catkin REQUIRED COMPONENTS
  message_generation
  std_msgs
)

add_message_files(
  FILES
  GameUserMsg.msg
)

add_service_files(
  FILES
  GetUserScore.srv
  SetGameDifficulty.srv
)

generate_messages(
  DEPENDENCIES
  std_msgs
)

catkin_package(
  CATKIN_DEPENDS message_runtime std_msgs
)
