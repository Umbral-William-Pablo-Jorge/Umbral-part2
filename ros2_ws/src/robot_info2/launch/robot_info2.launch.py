from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(package="robot_info2", executable="robot_info2_node", name="robot_info2_node", output="screen"),
    ])
