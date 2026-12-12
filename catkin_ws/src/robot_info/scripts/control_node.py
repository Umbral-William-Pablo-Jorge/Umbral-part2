#!/usr/bin/env python3
"""CONTROL_NODE: se ocupa SOLO del teclado. Traduce cada tecla en una orden y la publica en /keyboard_control."""
import pygame
import rospy
from std_msgs.msg import String

from robot_info.display import Display
from robot_info.renderer import Renderer
from robot_info.settings import C_BG, C_BORDER, C_CREAM, C_DIM, C_GOLD, C_MUTED, C_PANEL, C_PURPLE, C_PURPLE_BTN


class ControlNode(object):
    """Ventana pequeña que captura el teclado (pulsar y soltar) y publica las órdenes a 30 Hz mientras estén pulsadas."""

    # tecla -> orden. Las órdenes son cadenas descriptivas en MAYÚSCULAS, como pide el enunciado.
    KEYMAP = {
        pygame.K_UP: "UP", pygame.K_w: "UP",
        pygame.K_DOWN: "DOWN", pygame.K_s: "DOWN",
        pygame.K_LEFT: "LEFT", pygame.K_a: "LEFT",
        pygame.K_RIGHT: "RIGHT", pygame.K_d: "RIGHT",
        pygame.K_j: "AIM_LEFT", pygame.K_l: "AIM_RIGHT", pygame.K_k: "SHOOT",
        pygame.K_RETURN: "CONFIRM", pygame.K_KP_ENTER: "CONFIRM", pygame.K_SPACE: "CONFIRM",
        pygame.K_ESCAPE: "BACK",
        pygame.K_DELETE: "DELETE", pygame.K_x: "DELETE", pygame.K_BACKSPACE: "DELETE",
    }
    # filas de la leyenda: (teclas, órdenes, descripción)
    LEGEND = (
        ("Flechas / W A S D", ("UP", "DOWN", "LEFT", "RIGHT"), "Mover / elegir"),
        ("J", ("AIM_LEFT",), "Girar el puntero a la izquierda"),
        ("L", ("AIM_RIGHT",), "Girar el puntero a la derecha"),
        ("K", ("SHOOT",), "Disparar (mantener)"),
        ("Enter / Espacio", ("CONFIRM",), "Confirmar"),
        ("Esc", ("BACK",), "Atrás / Pausa"),
        ("Supr / X", ("DELETE",), "Borrar partida"),
    )
    WINDOW_SIZE = (520, 470)

    def __init__(self):
        rospy.init_node("control_node")
        self.__pub_keys = rospy.Publisher("/keyboard_control", String, queue_size=50)
        self.__rate = rospy.Rate(30)                       # 30 Hz: frecuencia de publicación mientras hay teclas pulsadas
        self.__display = Display("UMBRAL · Control", self.WINDOW_SIZE, fps=30, scaled=False)
        self.__renderer = Renderer()
        self.__pressed = set()                             # teclas físicas pulsadas ahora mismo
        self.__previous = set()                            # órdenes del ciclo anterior (para registrar solo las nuevas)
        self.__last_command = "-"

    def __read_keyboard(self):
        """Lee los eventos de teclado de la ventana. Devuelve False si se cierra la ventana."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN and event.key in self.KEYMAP:
                self.__pressed.add(event.key)
            elif event.type == pygame.KEYUP:
                self.__pressed.discard(event.key)
            elif event.type == pygame.WINDOWFOCUSLOST:
                self.__pressed.clear()                     # si la ventana pierde el foco no quedan teclas "pegadas"
        return True

    def __held_commands(self):
        return {self.KEYMAP[key] for key in self.__pressed}

    def __publish_commands(self, commands):
        for command in sorted(commands):
            self.__pub_keys.publish(String(data=command))
            self.__last_command = command
        for command in sorted(commands - self.__previous):
            rospy.loginfo("Tecla pulsada -> orden publicada: %s" % command)
        self.__previous = commands

    def __draw(self, commands):
        surface = self.__display.screen
        ui = self.__renderer
        surface.fill(C_BG)
        ui.text(surface, "UMBRAL · CONTROL", "pix", 16, C_CREAM, (24, 22))
        ui.text(surface, "Mantén esta ventana activa para jugar", "ui", 15, C_GOLD, (24, 56), "topleft", True)
        y = 92
        for keys, cmds, description in self.LEGEND:
            active = any(c in commands for c in cmds)
            row = pygame.Rect(20, y, 480, 38)
            pygame.draw.rect(surface, C_PURPLE_BTN if active else C_PANEL, row, border_radius=6)
            pygame.draw.rect(surface, C_PURPLE if active else C_BORDER, row, 1, border_radius=6)
            ui.text(surface, keys, "mono", 14, C_CREAM, (32, y + 19), "midleft", True)
            ui.text(surface, description, "ui", 14, C_CREAM if active else C_MUTED, (232, y + 19), "midleft")
            y += 44
        ui.text(surface, "Último comando publicado: %s" % self.__last_command, "mono", 13, C_GOLD, (24, 428), "midleft", True)
        ui.text(surface, "/keyboard_control · std_msgs/String", "mono", 11, C_DIM, (496, 458), "bottomright")
        self.__display.flip()

    def main(self):
        rospy.loginfo("Control node listo: la ventana de control captura el teclado.")
        while not rospy.is_shutdown():
            if not self.__read_keyboard():
                rospy.loginfo("Ventana de control cerrada.")
                break
            commands = self.__held_commands()
            self.__publish_commands(commands)
            self.__draw(commands)
            self.__rate.sleep()
        self.__display.close()
        rospy.signal_shutdown("control window closed")


if __name__ == "__main__":
    try:
        control = ControlNode()
        control.main()
    except rospy.ROSInterruptException:
        pass
