# UMBRAL · Robot Programming — práctica final (ROS1) · Partes I y II

Juego (pygame) controlado mediante nodos ROS1. Paquetes de este workspace:

| Paquete | Contenido |
|---|---|
| `robot_info` | Los 4 nodos (`info_user_node`, `game_node`, `control_node`, `result_game_node`), el código del juego (`src/robot_info/`), los assets y el launcher `launch/robot_info.launch` |
| `robotinfo_msgs` | Interfaces: `msg/GameUserMsg.msg`, `srv/GetUserScore.srv`, `srv/SetGameDifficulty.srv` |

La parte ROS2 (`robot_info2`, `robot_info_msgs`) está en `ros2_ws/` (ver su README).

## 1. Dependencias (Ubuntu 20.04 + ROS Noetic)

```bash
sudo apt install ros-noetic-desktop python3-catkin-tools xterm
pip3 install "pygame>=2.1"          # la versión de apt (1.9) es demasiado antigua
```

## 2. Compilar

```bash
cd ~/catkin_ws_UMBRAL_ROS
catkin_make
source devel/setup.bash
```

## 3. Ejecutar

### Todo el juego con un solo comando (launcher)

```bash
roslaunch robot_info robot_info.launch
# opciones:  player_color:=1|2|3   terminal:="gnome-terminal --"
```

Lanza `game_node`, `result_game_node`, `control_node` e `info_user_node` (este último en una terminal
propia porque pide datos por teclado). Orden de uso:

1. En la terminal de `info_user_node` introduce nombre completo, usuario, edad y dificultad (`easy`/`medium`/`hard`).
2. En la ventana **UMBRAL · Control** pulsa cualquier tecla para salir de la bienvenida y juega con
   flechas/WASD, `J`/`L` (apuntar), `K` (disparar), `Enter` (confirmar), `Esc` (atrás).
3. Al terminar la partida, `result_game_node` muestra usuario, puntuación final y el **porcentaje** que le devuelve `/user_score`.

### Nodo a nodo (una terminal cada uno, con `roscore` en marcha)

```bash
rosrun robot_info game_node.py
rosrun robot_info result_node.py        # nombre del nodo: result_game_node
rosrun robot_info control_node.py
rosrun robot_info info_user_node.py
```

## 4. Comunicación entre nodos

| Elemento | Tipo | De → A |
|---|---|---|
| `/user_information` | topic, `robotinfo_msgs/GameUserMsg` (`name`, `username`, `age`) | `info_user_node` → `game_node`, `result_game_node` |
| `/keyboard_control` | topic, `std_msgs/String` (`UP DOWN LEFT RIGHT` + `AIM_LEFT AIM_RIGHT SHOOT CONFIRM BACK DELETE`) | `control_node` → `game_node` (y `robot_info2_node` vía bridge) |
| `/result_information` | topic, `std_msgs/Int64` | `game_node` → `result_game_node` |
| `/user_score` | servicio `GetUserScore` (`string username` → `int64 score`) | cliente `result_game_node`, servidor `game_node` |
| `/difficulty` | servicio `SetGameDifficulty` (`string change_difficulty` → `bool success`) | cliente `info_user_node`, servidor `game_node` |

Fases de `game_node`: **phase1** Welcome → **phase2** Game → **phase3** Final (cada una es un método de la clase).

### Servicios

* `/user_score`: devuelve el **% de puntuación** del jugador (0–100) respecto a la puntuación de referencia de
  la campaña (27 salas + todos los enemigos de la tabla de niveles = 21 600 puntos; tope 100). Acepta usuario o nombre
  completo. Devuelve `-1` si ese jugador aún no tiene puntuación.
  ```bash
  rosservice call /user_score "username: 'player01'"
  ```
* `/difficulty`: `success=True` y cambia la dificultad solo si el juego está en **phase1**; `False` en cualquier otra
  fase o si el valor no es `easy`/`medium`/`hard`. La dificultad escala vida, velocidad y cadencia de los enemigos.
  ```bash
  rosservice call /difficulty "change_difficulty: 'hard'"
  ```

### Parámetros (privados de `game_node`)

| Parámetro | Tipo | Función |
|---|---|---|
| `/game_node/user_name` | string | Nombre del jugador (se guarda al recibir `/user_information`) |
| `/game_node/change_player_color` | int64 | Color del jugador, cambia en caliente: `1` rojo, `2` púrpura (defecto), `3` azul |
| `/game_node/screen_param` | string | Fase actual: `phase1`, `phase2` o `phase3` |

```bash
rosparam set /game_node/change_player_color 3
rosparam get /game_node/screen_param
```

## 5. Puente a ROS2

Ver `ros2_ws/README.md` (bridge de `/keyboard_control`, listener `robot_info2_node` y rosbag).
