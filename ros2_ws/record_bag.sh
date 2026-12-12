#!/usr/bin/env bash
# Graba en ROS2 los mensajes de /keyboard_control (llegan desde ROS1 por ros1_bridge).
# Genera la carpeta robot_info2.bag/ (formato rosbag2: metadata.yaml + .db3).
set -e
rm -rf robot_info2.bag
ros2 bag record -o robot_info2.bag /keyboard_control
