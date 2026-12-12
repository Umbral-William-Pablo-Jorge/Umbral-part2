#!/usr/bin/env python3
"""robot_info2_node (ROS2): escucha /keyboard_control, que llega desde ROS1 a través de ros1_bridge."""
import rclpy
from rclpy.node import Node
from std_msgs.msg import String


class RobotInfo2Node(Node):
    """Listener: registra cada orden de teclado (UP, DOWN, LEFT, RIGHT...) publicada por control_node en ROS1."""

    def __init__(self):
        super().__init__("robot_info2_node")
        self.__count = 0
        self.__subscription = self.create_subscription(String, "/keyboard_control", self.keyboard_callback, 50)
        self.get_logger().info("robot_info2_node listo: escuchando /keyboard_control (std_msgs/String) desde ROS1.")

    def keyboard_callback(self, msg):
        self.__count += 1
        self.get_logger().info("Orden recibida desde ROS1 [%d]: %s" % (self.__count, msg.data))


def main(args=None):
    rclpy.init(args=args)
    node = RobotInfo2Node()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
