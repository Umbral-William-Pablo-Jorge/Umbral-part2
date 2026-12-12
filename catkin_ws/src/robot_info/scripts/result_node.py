#!/usr/bin/env python3
"""RESULT_GAME_NODE: recibe los datos del jugador y la puntuación final, y muestra el resultado.

Parte II: es también el cliente del servicio /user_score: pide a GAME_NODE el porcentaje de puntuación del jugador."""
import rospy
from std_msgs.msg import Int64
from robotinfo_msgs.msg import GameUserMsg
from robotinfo_msgs.srv import GetUserScore


class ResultGameNode(object):
    SERVICE_TIMEOUT = 5.0                       # s esperando a que game_node ofrezca /user_score

    def __init__(self):
        rospy.init_node("result_game_node")
        self.__user = None                      # datos del jugador (se guardan dentro de la clase)
        self.__results = 0                      # cuántas puntuaciones finales se han recibido
        self.__client = rospy.ServiceProxy("/user_score", GetUserScore)
        self.__sub_user = rospy.Subscriber("/user_information", GameUserMsg, self.user_callback, queue_size=10)
        self.__sub_result = rospy.Subscriber("/result_information", Int64, self.result_callback, queue_size=10)

    def user_callback(self, msg):
        self.__user = {"name": msg.name, "username": msg.username, "age": msg.age}
        rospy.loginfo("Datos del jugador recibidos: %s (@%s), %d años." % (msg.name, msg.username, msg.age))

    def result_callback(self, msg):
        self.__results += 1
        if self.__user is None:
            username = "(jugador desconocido)"
            rospy.logwarn("Puntuación recibida antes que los datos del jugador.")
        else:
            username = self.__user["username"]
        rospy.loginfo("Puntuación final recibida: %d" % msg.data)
        rospy.loginfo("==================== RESULTADO FINAL ====================")
        rospy.loginfo("  Jugador: %s   Puntuación final: %d" % (username, msg.data))
        rospy.loginfo("=========================================================")
        if self.__user is not None:
            self.request_score_percentage(self.__user["username"])

    def request_score_percentage(self, username):
        """Cliente de /user_score: envía el nombre de usuario y muestra por terminal el porcentaje recibido."""
        try:
            rospy.wait_for_service("/user_score", timeout=self.SERVICE_TIMEOUT)
            response = self.__client(username)
        except (rospy.ROSException, rospy.ServiceException) as error:
            rospy.logwarn("No se pudo llamar a /user_score: %s" % error)
            return
        if response.score < 0:
            rospy.logwarn("game_node no tiene puntuación registrada para '%s'." % username)
        else:
            rospy.loginfo("Porcentaje de puntuación de %s (servicio /user_score): %d %%" % (username, response.score))

    def main(self):
        rospy.loginfo("Result node listo: esperando /user_information y /result_information...")
        rospy.spin()


if __name__ == "__main__":
    try:
        result_node = ResultGameNode()
        result_node.main()
    except rospy.ROSInterruptException:
        pass
