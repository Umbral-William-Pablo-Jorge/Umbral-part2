from glob import glob
from setuptools import setup

package_name = "robot_info2"

setup(
    name=package_name,
    version="1.0.0",
    packages=[package_name],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/launch", glob("launch/*.launch.py")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="UMBRAL team",
    maintainer_email="you@example.com",
    description="Listener ROS2 de /keyboard_control (puente ros1_bridge) del juego UMBRAL.",
    license="MIT",
    entry_points={
        "console_scripts": [
            "robot_info2_node = robot_info2.robot_info2_node:main",
        ],
    },
)
