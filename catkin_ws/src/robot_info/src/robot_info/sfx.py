"""Efectos de sonido de UMBRAL generados por código (no hace falta ningún archivo de audio)."""
import random
from array import array

import pygame


class Sfx:
    """Efectos de sonido generados por código (no hace falta ningún archivo de audio)."""

    def __init__(self):
        self.ok = False
        self.s = {}
        try:
            pygame.mixer.init(22050, -16, 1, 512)
            self.ok = True
        except Exception:
            return
        try:
            self.s["shoot"] = self._seq([(720, .05)], .12, slide=-380)
            self.s["hit"] = self._seq([(240, .04)], .16, "noise")
            self.s["kill"] = self._seq([(300, .12)], .22, "noise", slide=-200)
            self.s["hurt"] = self._seq([(200, .22)], .28, "saw", slide=-120)
            self.s["coin"] = self._seq([(900, .05), (1350, .08)], .14)
            self.s["potion"] = self._seq([(600, .07), (800, .07), (1100, .1)], .16)
            self.s["clear"] = self._seq([(523, .09), (659, .09), (784, .09), (1046, .18)], .18)
            self.s["select"] = self._seq([(520, .035)], .10)
            self.s["ok"] = self._seq([(660, .05), (880, .08)], .14)
            self.s["deny"] = self._seq([(140, .16)], .18, "saw")
            self.s["win"] = self._seq([(523, .12), (659, .12), (784, .12), (1046, .12), (1318, .3)], .2)
            self.s["lose"] = self._seq([(330, .2), (277, .2), (220, .2), (165, .4)], .2, "saw")
            self.s["door"] = self._seq([(110, .35)], .2, "saw", slide=140)
            self.s["pause"] = self._seq([(440, .05), (330, .07)], .12)
        except Exception:
            self.ok = False

    @staticmethod
    def _seq(notes, vol, kind="square", slide=0):
        rate = 22050
        buf = array("h")
        for freq, dur in notes:
            n = int(rate * dur)
            phase = 0.0
            for i in range(n):
                f = freq + slide * (i / n)
                phase += f / rate
                if kind == "square":
                    v = 1.0 if (phase % 1.0) < 0.5 else -1.0
                elif kind == "saw":
                    v = 2.0 * (phase % 1.0) - 1.0
                else:
                    v = random.uniform(-1, 1)
                env = (1 - i / n) ** 1.3
                buf.append(int(v * env * vol * 32767))
        return pygame.mixer.Sound(buffer=buf.tobytes())

    def play(self, name):
        if self.ok and name in self.s:
            self.s[name].play()
