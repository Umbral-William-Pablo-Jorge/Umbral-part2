# UMBRAL · ROS2 (`robot_info2`) + `ros1_bridge`

| Paquete | Contenido |
|---|---|
| `robot_info2` | `robot_info2/robot_info2_node.py`: listener de `/keyboard_control` (`std_msgs/String`) |
| `robot_info_msgs` | **EXTRA**: `GameUserMsg`, `GetUserScore`, `SetGameDifficulty` en ROS2 + `mapping_rules.yaml` para `ros1_bridge` |

## 1. Compilar

```bash
source /opt/ros/<distro_ros2>/setup.bash
cd ros2_ws
colcon build --packages-select robot_info_msgs robot_info2
source install/setup.bash
```

## 2. Parte obligatoria: bridge de `/keyboard_control` (ros1_bridge binario)

Cada paso en una terminal distinta:

```bash
# T1 · ROS1
source /opt/ros/noetic/setup.bash && roscore

# T2 · ROS1 (juego): lanza el juego completo
source /opt/ros/noetic/setup.bash && source ~/catkin_ws_UMBRAL_ROS/devel/setup.bash
roslaunch robot_info robot_info.launch

# T3 · bridge (primero ROS1, después ROS2)
source /opt/ros/noetic/setup.bash && source /opt/ros/<distro_ros2>/setup.bash
ros2 run ros1_bridge dynamic_bridge --bridge-all-1to2-topics

# T4 · listener ROS2
source /opt/ros/<distro_ros2>/setup.bash && source ~/ros2_ws/install/setup.bash
ros2 run robot_info2 robot_info2_node          # o: ros2 launch robot_info2 robot_info2.launch.py

# T5 · rosbag ROS2 (crea la carpeta robot_info2.bag/)
cd ~/ros2_ws && ./record_bag.sh                # = ros2 bag record -o robot_info2.bag /keyboard_control
```

Pulsa teclas en la ventana de control: el listener muestra cada orden y el rosbag las graba.
Comprobar la grabación: `ros2 bag info robot_info2.bag`.

## 3. EXTRA: bridge de mensajes y servicios personalizados (ros1_bridge desde fuente)

1. Compila el workspace ROS1 (contiene `robotinfo_msgs`) y el ROS2 (contiene `robot_info_msgs`, que exporta `mapping_rules.yaml`).
2. En una terminal con **ROS1, ROS2 y el workspace ROS2 ya sourceados** (en ese orden), recompila el bridge:
   ```bash
   source /opt/ros/noetic/setup.bash
   source ~/catkin_ws_UMBRAL_ROS/devel/setup.bash
   source /opt/ros/<distro_ros2>/setup.bash
   source ~/ros2_ws/install/setup.bash
   mkdir -p ~/ros1_bridge_ws/src && cd ~/ros1_bridge_ws
   git clone -b <distro_ros2> https://github.com/ros2/ros1_bridge src/ros1_bridge
   colcon build --packages-select ros1_bridge --cmake-force-configure
   source install/setup.bash
   ```
3. Comprueba los pares y arranca el bridge:
   ```bash
   ros2 run ros1_bridge dynamic_bridge --print-pairs | grep robot
   ros2 run ros1_bridge dynamic_bridge --bridge-all-topics
   ```
   Deben aparecer `robotinfo_msgs/GameUserMsg ↔ robot_info_msgs/GameUserMsg` y los dos servicios.
4. Pruebas desde ROS2: `ros2 topic echo /user_information`, `ros2 service call /difficulty robot_info_msgs/srv/SetGameDifficulty "{change_difficulty: 'easy'}"`.
