#!/usr/bin/env python3
# Configura el paquete Python importable "robot_info" (carpeta src/robot_info) para catkin.
from setuptools import setup
from catkin_pkg.python_setup import generate_distutils_setup

setup(**generate_distutils_setup(
    packages=['robot_info'],
    package_dir={'': 'src'},
))
