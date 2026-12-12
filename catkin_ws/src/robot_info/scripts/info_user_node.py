#!/usr/bin/env python3
"""INFO_USER_NODE: pide los datos del jugador por terminal, los valida y los publica en /user_information.

Parte II: además pregunta la dificultad y la envía al servicio /difficulty de GAME_NODE (solo válido en phase1)."""
import rospy
from robotinfo_msgs.msg import GameUserMsg
from robotinfo_msgs.srv import SetGameDifficulty


class InfoUserNode(object):
    """Un nodo = una clase. Todos los datos viven en la instancia (no hay variables globales)."""

    MAX_AGE = 120
    DIFFICULTIES = ("easy", "medium", "hard")
    DEFAULT_DIFFICULTY = "medium"
    SERVICE_TIMEOUT = 10.0                                  # s esperando a que game_node ofrezca /difficulty

    def __init__(self):
        rospy.init_node("info_user_node")
        # latch=True: GAME_NODE y RESULT_GAME_NODE reciben el último mensaje aunque arranquen más tarde
        self.__pub_user = rospy.Publisher("/user_information", GameUserMsg, queue_size=10, latch=True)
        self.__name = None
        self.__username = None
        self.__age = None
        self.__difficulty = self.DEFAULT_DIFFICULTY

    # ------------------------------------------------------------------ validación
    @staticmethod
    def validate_name(raw):
        """Nombre completo: 2-60 caracteres, solo letras (con tildes), espacios, guion, apóstrofo o punto."""
        value = " ".join(raw.split())                       # recorta y colapsa espacios
        if len(value) < 2 or len(value) > 60:
            raise ValueError("El nombre debe tener entre 2 y 60 caracteres.")
        if not all(c.isalpha() or c in " -'." for c in value) or not any(c.isalpha() for c in value):
            raise ValueError("El nombre solo puede contener letras, espacios, guiones o apóstrofos.")
        return value

    @staticmethod
    def validate_username(raw):
        """Usuario: 3-20 caracteres, solo letras, números o guion bajo, sin espacios."""
        value = raw.strip()
        if len(value) < 3 or len(value) > 20:
            raise ValueError("El usuario debe tener entre 3 y 20 caracteres.")
        if not all(c.isalnum() or c == "_" for c in value) or not value.isascii():
            raise ValueError("El usuario solo puede contener letras (sin tildes), números y guion bajo.")
        return value

    @classmethod
    def validate_age(cls, raw):
        """Edad: número entero entre 1 y 120."""
        value = raw.strip()
        if not value.isdigit():
            raise ValueError("La edad debe ser un número entero (sin signo ni decimales).")
        age = int(value)
        if age < 1 or age > cls.MAX_AGE:
            raise ValueError("La edad debe estar entre 1 y %d." % cls.MAX_AGE)
        return age

    @classmethod
    def validate_difficulty(cls, raw):
        """Dificultad: easy, medium o hard (Enter = medium)."""
        value = raw.strip().lower() or cls.DEFAULT_DIFFICULTY
        if value not in cls.DIFFICULTIES:
            raise ValueError("La dificultad debe ser easy, medium o hard.")
        return value

    # ------------------------------------------------------------------ petición interactiva
    def __ask(self, prompt, validator):
        """Repite la pregunta hasta que el dato sea válido."""
        while not rospy.is_shutdown():
            raw = input(prompt)
            try:
                return validator(raw)
            except ValueError as error:
                rospy.logwarn("Dato no válido: %s" % error)
        raise rospy.ROSInterruptException("shutdown")

    def request_user_data(self):
        rospy.loginfo("Introduce los datos del jugador:")
        self.__name = self.__ask("  Nombre completo: ", self.validate_name)
        self.__username = self.__ask("  Nombre de usuario: ", self.validate_username)
        self.__age = self.__ask("  Edad: ", self.validate_age)
        rospy.loginfo("Datos validados: nombre='%s', usuario='%s', edad=%d" %
                      (self.__name, self.__username, self.__age))

    def request_difficulty(self):
        """Pregunta la dificultad y llama a /difficulty. Se hace ANTES de publicar los datos del jugador:
        hasta entonces GAME_NODE sigue en la pantalla inicial (phase1) y el servicio responde True."""
        self.__difficulty = self.__ask("  Dificultad (easy / medium / hard) [medium]: ", self.validate_difficulty)
        try:
            rospy.wait_for_service("/difficulty", timeout=self.SERVICE_TIMEOUT)
            client = rospy.ServiceProxy("/difficulty", SetGameDifficulty)
            response = client(self.__difficulty)
        except (rospy.ROSException, rospy.ServiceException) as error:
            rospy.logwarn("No se pudo llamar a /difficulty (%s): el juego usará la dificultad por defecto." % error)
            return
        if response.success:
            rospy.loginfo("Dificultad '%s' aceptada por game_node." % self.__difficulty)
        else:
            rospy.logwarn("game_node rechazó la dificultad '%s' (¿ya ha salido de phase1?)." % self.__difficulty)

    def publish_user_information(self):
        msg = GameUserMsg()
        msg.name = self.__name
        msg.username = self.__username
        msg.age = self.__age
        self.__pub_user.publish(msg)
        rospy.loginfo("Información del jugador publicada en /user_information.")

    def main(self):
        try:
            self.request_user_data()
            self.request_difficulty()
        except (EOFError, KeyboardInterrupt):
            rospy.logwarn("Entrada cancelada: no se publica ningún dato.")
            return
        self.publish_user_information()
        rospy.spin()            # el nodo sigue vivo para que el mensaje "latched" siga disponible


if __name__ == "__main__":
    try:
        info_user = InfoUserNode()
        info_user.main()
    except rospy.ROSInterruptException:
        pass
