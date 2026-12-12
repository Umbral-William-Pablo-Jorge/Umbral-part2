cmake_minimum_required(VERSION 3.0.2)
project(robot_info)

find_package(catkin REQUIRED COMPONENTS
  rospy
  std_msgs
  robotinfo_msgs
)

## Instala el paquete Python importable (src/robot_info) declarado en setup.py
catkin_python_setup()

catkin_package(
  CATKIN_DEPENDS rospy std_msgs robotinfo_msgs
)

## Nodos ejecutables
catkin_install_python(PROGRAMS
  scripts/info_user_node.py
  scripts/game_node.py
  scripts/control_node.py
  scripts/result_node.py
  DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION}
)

## Sprites, fondos y fuentes del juego, y el launch file
install(DIRECTORY assets launch
  DESTINATION ${CATKIN_PACKAGE_SHARE_DESTINATION}
)
