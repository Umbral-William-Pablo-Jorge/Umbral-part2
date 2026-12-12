#!/usr/bin/env python3
"""GAME_NODE: lógica principal del juego, dividida en tres fases: Welcome, Game y Final.

Parte II: ofrece los servicios /user_score (GetUserScore) y /difficulty (SetGameDifficulty) y mantiene los
parámetros privados ~user_name, ~change_player_color y ~screen_param (/game_node/...)."""
import threading
import time

import rospy
from std_msgs.msg import Int64, String

from robotinfo_msgs.msg import GameUserMsg
from robotinfo_msgs.srv import GetUserScore, GetUserScoreResponse, SetGameDifficulty, SetGameDifficultyResponse
from robot_info.display import Display
from robot_info.renderer import Renderer
from robot_info.session import GameSession
from robot_info.settings import BIOMES, DEFAULT_DIFFICULTY, DIFFICULTY_LEVELS, reference_max_score
from robot_info.sfx import Sfx
from robot_info.sprites import PLAYER_COLORS, Assets, Biome


class GameNode(object):
    """Recibe los datos del jugador y las órdenes de teclado, ejecuta el juego y publica la puntuación final."""

    HOLD_TIMEOUT = 0.15                                   # s sin recibir una orden para darla por soltada
    HELD_COMMANDS = ("UP", "DOWN", "LEFT", "RIGHT", "SHOOT")          # órdenes continuas (se mantienen pulsadas)
    KNOWN_COMMANDS = HELD_COMMANDS + ("CONFIRM", "BACK", "DELETE", "AIM_LEFT", "AIM_RIGHT")
    PARAM_PERIOD = 0.25                                   # s entre lecturas del parámetro change_player_color
    DEFAULT_COLOR = 2                                     # 1 rojo, 2 púrpura, 3 azul

    def __init__(self):
        rospy.init_node("game_node")
        self.__lock = threading.Lock()                    # los callbacks de ROS corren en otros hilos
        self.__user = None                                # datos del jugador (dict) cuando llegan
        self.__last_seen = {}                             # orden -> última vez que se recibió
        self.__edges = []                                 # órdenes recién pulsadas (pendientes de procesar)
        self.__display = None
        self.__renderer = None
        self.__assets = None
        self.__biomes = None
        self.__sfx = None
        self.__session = None
        # --- Parte II: fase actual, dificultad, puntuaciones por jugador y parámetros -------------------
        self.__phase = "phase1"                           # phase1 (Welcome) | phase2 (Game) | phase3 (Final)
        self.__difficulty = DEFAULT_DIFFICULTY            # easy | medium | hard (solo cambia en phase1)
        self.__scores = {}                                # usuario o nombre (minúsculas) -> última puntuación final
        self.__max_score = reference_max_score()          # puntuación de referencia para el porcentaje
        self.__color = self.DEFAULT_COLOR                 # color del jugador actualmente aplicado
        self.__last_param_check = 0.0
        rospy.set_param("~user_name", "")
        rospy.set_param("~screen_param", self.__phase)
        initial = rospy.get_param("~change_player_color", self.DEFAULT_COLOR)
        self.__color = initial if self.__valid_color(initial) else self.DEFAULT_COLOR
        rospy.set_param("~change_player_color", self.__color)
        self.__srv_score = rospy.Service("/user_score", GetUserScore, self.user_score_service)
        self.__srv_difficulty = rospy.Service("/difficulty", SetGameDifficulty, self.difficulty_service)
        self.__pub_result = rospy.Publisher("/result_information", Int64, queue_size=10, latch=True)
        self.__sub_user = rospy.Subscriber("/user_information", GameUserMsg, self.user_callback, queue_size=10)
        self.__sub_keys = rospy.Subscriber("/keyboard_control", String, self.keyboard_callback, queue_size=100)

    # ------------------------------------------------------------------ callbacks de ROS
    def user_callback(self, msg):
        with self.__lock:
            self.__user = {"name": msg.name, "username": msg.username, "age": int(msg.age)}
        rospy.set_param("~user_name", msg.name)
        rospy.loginfo("Datos del jugador recibidos: %s (@%s), %d años." % (msg.name, msg.username, msg.age))

    def keyboard_callback(self, msg):
        command = msg.data.strip().upper()
        if command not in self.KNOWN_COMMANDS:
            rospy.logwarn("Orden de teclado desconocida: '%s'" % msg.data)
            return
        now = time.monotonic()
        with self.__lock:
            previous = self.__last_seen.get(command, -1e9)
            self.__last_seen[command] = now
            if now - previous > self.HOLD_TIMEOUT:        # llega tras un silencio: es una pulsación nueva
                self.__edges.append(command)

    # ------------------------------------------------------------------ servicios (Parte II)
    def difficulty_service(self, request):
        """/difficulty: cambia la dificultad (easy | medium | hard) solo mientras el juego está en phase1."""
        wanted = request.change_difficulty.strip().lower()
        with self.__lock:
            in_phase1 = self.__phase == "phase1"
            valid = wanted in DIFFICULTY_LEVELS
            if in_phase1 and valid:
                self.__difficulty = wanted
        if not in_phase1:
            rospy.logwarn("Difficulty change '%s' rejected: the game is not in phase1." % wanted)
            return SetGameDifficultyResponse(success=False)
        if not valid:
            rospy.logwarn("Difficulty '%s' not valid (use easy, medium or hard)." % request.change_difficulty)
            return SetGameDifficultyResponse(success=False)
        rospy.loginfo("Difficulty set to '%s'." % wanted)
        return SetGameDifficultyResponse(success=True)

    def user_score_service(self, request):
        """/user_score: devuelve el % de la puntuación del jugador (0-100), o -1 si ese jugador no tiene puntuación."""
        key = request.username.strip().lower()
        with self.__lock:
            score = self.__scores.get(key)
        if score is None:
            rospy.logwarn("Score requested for '%s', but there is no score for that user yet." % request.username)
            return GetUserScoreResponse(score=-1)
        percent = int(min(100, round(100.0 * score / self.__max_score)))
        rospy.loginfo("Score of '%s': %d points = %d%% of the reference score (%d)." %
                      (request.username, score, percent, self.__max_score))
        return GetUserScoreResponse(score=percent)

    # ------------------------------------------------------------------ parámetros (Parte II)
    @staticmethod
    def __valid_color(value):
        return isinstance(value, int) and not isinstance(value, bool) and value in PLAYER_COLORS

    def __set_phase(self, phase):
        with self.__lock:
            self.__phase = phase
        rospy.set_param("~screen_param", phase)

    def __sync_params(self, force=False):
        """Lee ~change_player_color (como mucho 4 veces por segundo) y recolorea al jugador si cambió."""
        now = time.monotonic()
        if not force and now - self.__last_param_check < self.PARAM_PERIOD:
            return
        self.__last_param_check = now
        value = rospy.get_param("~change_player_color", self.__color)
        if value != self.__color:
            if self.__valid_color(value):
                self.__color = value
                rospy.loginfo("Player colour changed to %s." % PLAYER_COLORS[value][1])
            else:
                rospy.logwarn("change_player_color=%r not valid (1 red, 2 purple, 3 blue): keeping %s." %
                              (value, PLAYER_COLORS[self.__color][1]))
                rospy.set_param("~change_player_color", self.__color)
        if self.__assets is not None:
            self.__assets.set_player_color(self.__color)

    # ------------------------------------------------------------------ utilidades
    def __get_user(self):
        with self.__lock:
            return dict(self.__user) if self.__user else None

    def __poll_input(self):
        """Devuelve (pulsaciones nuevas, órdenes mantenidas) y vacía la cola de pulsaciones."""
        now = time.monotonic()
        with self.__lock:
            edges, self.__edges = self.__edges, []
            held = {c for c in self.HELD_COMMANDS if now - self.__last_seen.get(c, -1e9) < self.HOLD_TIMEOUT}
        return edges, held

    def __open_window(self):
        if self.__display is None:
            self.__display = Display("UMBRAL · Juego")
            self.__renderer = Renderer()
            self.__assets = Assets()
            self.__biomes = [Biome(i) for i in range(len(BIOMES))]
            self.__sfx = Sfx()
            self.__sync_params(force=True)
            self.__display.set_icon(self.__assets.get("player_idle", 2))

    @staticmethod
    def calculate_final_score(summary):
        """Puntuación final = enemigos (+90) + niveles superados (+100) + objetos (+10) - penalizaciones (nunca < 0)."""
        total = summary["enemy_pts"] + summary["room_pts"] + summary["item_pts"] - summary["penalty"]
        return max(0, int(total))

    # ------------------------------------------------------------------ FASE 1: bienvenida
    def welcome_phase(self):
        """Espera los datos del jugador, los guarda y lo saluda por su nombre. Devuelve False si se cierra la ventana."""
        self.__set_phase("phase1")
        rospy.loginfo("Welcome phase started.")
        self.__open_window()
        start = time.monotonic()
        greeted = False
        while not rospy.is_shutdown():
            self.__display.tick()
            if not self.__display.pump():
                return False
            self.__sync_params()
            edges, _ = self.__poll_input()
            user = self.__get_user()
            name, username = (user["name"], user["username"]) if user else (None, None)
            self.__renderer.draw_welcome(self.__display.screen, self.__assets, time.monotonic() - start, name, username)
            self.__display.flip()
            if user and not greeted:
                rospy.loginfo("Welcome, %s! User data received. Press any key in the control window." % user["name"])
                greeted = True
            if user and edges:
                return True
        return False

    # ------------------------------------------------------------------ FASE 2: juego
    def game_phase(self):
        """Ejecuta el juego (menú, ranuras, niveles...) hasta que termine la partida. Devuelve el motivo del fin."""
        self.__set_phase("phase2")                         # a partir de aquí /difficulty responde False
        rospy.loginfo("Game phase started.")
        user = self.__get_user()
        with self.__lock:
            difficulty = self.__difficulty
        rospy.loginfo("Playing on '%s' difficulty." % difficulty)
        self.__session = GameSession(self.__display.screen, self.__assets, self.__biomes, self.__sfx,
                                     self.__renderer, user["username"], difficulty)
        self.__poll_input()                                # descarta pulsaciones anteriores
        while not rospy.is_shutdown():
            dt = self.__display.tick()
            if not self.__display.pump():
                self.__session.end("closed")
            self.__sync_params()
            edges, held = self.__poll_input()
            for command in edges:                          # pulsaciones nuevas (menús, giro del puntero, pausa...)
                self.__session.press(command)
            self.__session.set_held(held)                  # movimiento y disparo continuos
            self.__session.update(dt)
            self.__session.draw()
            self.__display.flip()
            if self.__session.ended:
                rospy.loginfo("Game phase finished (reason: %s)." % self.__session.ended["reason"])
                return self.__session.ended["reason"]
        return "shutdown"

    # ------------------------------------------------------------------ FASE 3: final
    def final_phase(self, reason):
        """Calcula la puntuación final, la publica en /result_information y ofrece jugar de nuevo o salir.
        Devuelve True si el jugador quiere jugar otra vez."""
        self.__set_phase("phase3")
        rospy.loginfo("Final phase reached, calculating score.")
        summary = self.__session.final
        score = self.calculate_final_score(summary)
        rospy.loginfo("Score breakdown: enemies %d + levels %d + items %d - penalties %d = %d" %
                      (summary["enemy_pts"], summary["room_pts"], summary["item_pts"], summary["penalty"], score))
        user = self.__get_user()
        if user:                                           # se guarda ANTES de publicar: /user_score ya puede responder
            with self.__lock:
                self.__scores[user["username"].lower()] = score
                self.__scores[user["name"].lower()] = score
        self.__pub_result.publish(Int64(data=score))
        rospy.loginfo("Final score published on /result_information: %d" % score)
        if reason in ("closed", "shutdown"):
            return False
        user = self.__get_user()
        selected = 0
        start = time.monotonic()
        self.__poll_input()
        while not rospy.is_shutdown():
            self.__display.tick()
            if not self.__display.pump():
                return False
            self.__sync_params()
            edges, _ = self.__poll_input()
            for command in edges:
                if command in ("UP", "DOWN"):
                    selected = 1 - selected
                elif command == "CONFIRM":
                    return selected == 0
                elif command == "BACK":
                    return False
            self.__renderer.draw_final(self.__display.screen, self.__assets, time.monotonic() - start,
                                       user, summary, score, selected, True)
            self.__display.flip()
        return False

    # ------------------------------------------------------------------ bucle principal
    def main(self):
        if self.welcome_phase():
            while not rospy.is_shutdown():
                reason = self.game_phase()
                if reason == "shutdown":
                    break
                if not self.final_phase(reason):
                    break
        self.__shutdown()

    def __shutdown(self):
        rospy.loginfo("Game node finished.")
        if not rospy.is_shutdown():
            rospy.sleep(0.5)                              # deja que el resultado llegue a result_game_node
        if self.__display is not None:
            self.__display.close()
        rospy.signal_shutdown("game finished")


if __name__ == "__main__":
    try:
        game = GameNode()
        game.main()
    except rospy.ROSInterruptException:
        pass
