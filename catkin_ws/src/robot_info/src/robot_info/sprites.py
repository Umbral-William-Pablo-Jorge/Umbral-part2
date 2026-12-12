"""Sprites, imágenes y fondos de UMBRAL."""
import colorsys
import os
from collections import Counter

import pygame

from .settings import *  # noqa: F401,F403


# escala original con la que se exportaron los sprites (píxel lógico = N px)
SRC_SCALE = {"player_idle": 8, "player_walk": 8, "player_hurt": 8, "player_shoot": 8,
             "slime": 7, "bat": 7, "skeleton": 7, "acolyte": 7, "merchant": 7,
             "coin": 6, "heart": 6, "fireball": 6, "arrow": 6, "potion": 6, "spikes": 6,
             # contenido ampliado (píxel lógico de 6 px; el jefe, de 8 px)
             "prop_altar": 6, "prop_antorcha": 6, "prop_barril": 6, "prop_brasero": 6, "prop_cadena": 6,
             "prop_columna": 6, "prop_cristal": 6, "prop_estandarte": 6, "prop_huesos": 6, "prop_setas": 6,
             "prop_urna": 6, "prop_cofre": 6, "e_arana": 6, "e_caballero": 6, "e_mimico": 6, "e_espectro": 6,
             "e_golem": 6, "e_hongo": 6, "e_rata": 6, "e_serpiente": 6, "t_veneno_on": 6, "t_veneno_off": 6,
             "t_vent_on": 6, "t_vent_off": 6, "t_runa_on": 6, "t_runa_off": 6, "t_sierra_on": 6, "t_sierra_off": 6,
             "boss_reposo": 8, "boss_ataque": 8, "boss_furia": 8,
             # Bestiario II y jefes de bloque
             "e2_enredadera": 6, "e2_escarabajo": 6, "e2_gargola": 6, "e2_larva": 6, "e2_mano": 6,
             "e2_mosquito": 6, "e2_sapo": 6, "e2_arquero": 6, "sep_reposo": 8, "sep_ataque": 8, "sep_furia": 8,
             "mat_reposo": 8, "mat_ataque": 8, "mat_furia": 8}
FALLBACK = {"player_idle": ((8, 12), (150, 90, 230)), "player_walk": ((8, 12), (150, 90, 230)),
            "player_hurt": ((8, 12), (230, 90, 90)), "player_shoot": ((12, 12), (150, 90, 230)),
            "slime": ((10, 6), (100, 190, 150)), "bat": ((10, 5), (90, 60, 150)),
            "skeleton": ((8, 10), (210, 210, 220)), "acolyte": ((10, 9), (220, 90, 90)),
            "merchant": ((8, 12), (200, 160, 80)), "coin": ((6, 6), C_GOLD),
            "heart": ((6, 5), C_RED), "fireball": ((8, 7), (240, 140, 60)),
            "arrow": ((8, 7), C_GOLD), "potion": ((5, 6), (120, 220, 180)), "spikes": ((12, 4), (170, 175, 190))}


# Colores del jugador (parámetro change_player_color): valor -> tono HSV (None = sprite original, púrpura)
PLAYER_COLORS = {1: (0.0, "Red"), 2: (None, "Purple"), 3: (0.60, "Blue")}
PLAYER_SPRITES = ("player_idle", "player_walk", "player_shoot")      # player_hurt conserva su rojo de impacto


class Assets:
    """Carga los sprites, los reduce a su píxel lógico y los reescala sin suavizar."""

    def __init__(self):
        self.logic = {}
        self.cache = {}
        self.__original = {}                 # sprites del jugador sin recolorear
        self.__player_color = 2
        for name, src in SRC_SCALE.items():
            path = os.path.join(ASSETS, name + ".png")
            try:
                img = pygame.image.load(path).convert_alpha()
                small = pygame.transform.scale(img, (max(1, img.get_width() // src),
                                                     max(1, img.get_height() // src)))
            except Exception:  # sin sprite: forma de color (el jugador sigue siendo púrpura)
                size, col = FALLBACK.get(name, ((10, 10), (170, 60, 90)))
                small = pygame.Surface(size, pygame.SRCALPHA)
                small.fill(col)
            self.logic[name] = small
            if name in PLAYER_SPRITES:
                self.__original[name] = small
        self.floor_tiles = self._split("floor.png", soften=True)
        self.wall_tiles = self._split("wall.png")
        self.door_open = self._load("door_open.png")
        self.door_closed = self._load("door_closed.png")
        self.shadow = pygame.Surface((40, 12), pygame.SRCALPHA)
        pygame.draw.ellipse(self.shadow, (0, 0, 0, 90), self.shadow.get_rect())

    def set_player_color(self, value):
        """Recolorea los sprites del jugador (1 rojo, 2 púrpura, 3 azul). Devuelve False si el valor no es válido."""
        if value not in PLAYER_COLORS:
            return False
        if value == self.__player_color:
            return True
        hue = PLAYER_COLORS[value][0]
        for name, base in self.__original.items():
            self.logic[name] = base if hue is None else self.__shift_hue(base, hue)
        self.__player_color = value
        self.cache.clear()                   # los sprites escalados guardados ya no valen
        return True

    @staticmethod
    def __shift_hue(surface, hue):
        """Copia del sprite con el tono cambiado; blancos, grises y negros (ojos, contornos) se respetan."""
        out = surface.copy()
        for x in range(out.get_width()):
            for y in range(out.get_height()):
                r, g, b, a = out.get_at((x, y))
                h, sat, val = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
                if a and sat > 0.25:
                    r2, g2, b2 = colorsys.hsv_to_rgb(hue, sat, val)
                    out.set_at((x, y), (int(r2 * 255), int(g2 * 255), int(b2 * 255), a))
        return out

    def _load(self, fname):
        try:
            return pygame.image.load(os.path.join(ASSETS, fname)).convert()
        except Exception:
            s = pygame.Surface((128, 128))
            s.fill(C_STONE)
            return s

    def _split(self, fname, soften=False):
        img = self._load(fname)
        if soften:      # juntas menos negras, como en el diseño
            px = pygame.PixelArray(img)
            px.replace((9, 11, 16), (25, 28, 36))
            del px
        tiles = []
        for (x, y) in ((0, 0), (64, 0), (0, 64), (64, 64)):
            tiles.append(img.subsurface((x, y, 64, 64)).copy())
        return tiles

    def get(self, name, k, flip=False, angle=0):
        key = (name, k, flip, angle)
        s = self.cache.get(key)
        if s is None:
            base = self.logic[name]
            s = pygame.transform.scale(base, (base.get_width() * k, base.get_height() * k))
            if flip:
                s = pygame.transform.flip(s, True, False)
            if angle:
                s = pygame.transform.rotate(s, angle)
            self.cache[key] = s
        return s

    def flash(self, name, k):
        key = ("flash", name, k)
        s = self.cache.get(key)
        if s is None:
            base = self.get(name, k)
            m = pygame.mask.from_surface(base)
            s = m.to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0))
            self.cache[key] = s
        return s

    def stone(self, name, k):
        """Versión gris (piedra) de un sprite."""
        key = ("stone", name, k)
        s = self.cache.get(key)
        if s is None:
            s = self.get(name, k).copy()
            s.fill((120, 126, 142), special_flags=pygame.BLEND_RGB_MULT)
            self.cache[key] = s
        return s

    def enemy_arrow(self, angle):
        key = ("earrow", int(angle))
        s = self.cache.get(key)
        if s is None:
            s = self.get("arrow", 3).copy()
            s.fill((255, 105, 95), special_flags=pygame.BLEND_RGB_MULT)
            s = pygame.transform.rotate(s, angle)
            self.cache[key] = s
        return s



class Biome:
    """Un fondo (Cripta, Catacumbas, Santuario): copia el marco de muros del fondo y reconstruye el
    suelo baldosa a baldosa con sus colores, para poder poner la decoración como objetos reales."""
    RING = (pygame.Rect(0, 0, 1280, 48), pygame.Rect(0, 752, 1280, 48),
            pygame.Rect(0, 48, 48, 704), pygame.Rect(1232, 48, 48, 704))

    def __init__(self, idx):
        self.idx = idx
        self.d = BIOMES[idx]
        try:
            self.bg = pygame.image.load(os.path.join(ASSETS, self.d["bg"])).convert()
        except Exception:
            self.bg = None
        self.grout, self.bodies = (27, 30, 37), [(35, 39, 46), (32, 36, 44), (37, 42, 50)]
        self.wall, self.hi = (69, 74, 84), (87, 94, 110)
        if self.bg:
            cnt = Counter(self.bg.get_at((x, y))[:3] for x in range(48, 1232, 4) for y in range(48, 752, 4))
            top = [c for c, _ in cnt.most_common(4)]
            self.grout = min(top, key=sum)
            self.bodies = [c for c in top if c != self.grout]
            strip = Counter(self.bg.get_at((x, y))[:3] for x in range(60, 560, 2) for y in range(24, 46, 2))
            self.wall = next(c for c, _ in strip.most_common() if c != self.grout)
            hi = Counter(self.bg.get_at((x, y))[:3] for x in range(60, 560, 2) for y in range(16, 24, 2))
            self.hi = hi.most_common(1)[0][0]

    def compose(self, rnd):
        cv = pygame.Surface((1280, 800))
        cv.fill(C_DEEP)
        if self.bg:
            for r in self.RING:
                cv.blit(self.bg, r, r)
        else:
            pygame.draw.rect(cv, self.wall, (16, 16, 1248, 768))
        cv.set_clip(pygame.Rect(48, 48, 1184, 704))
        for j in range(12):
            for k in range(20):
                x, y = 64 * k, 64 * j
                pygame.draw.rect(cv, self.grout, (x, y, 64, 64))        # junta de 8 px (arriba e izquierda)
                body = rnd.choice(self.bodies)
                pygame.draw.rect(cv, body, (x + 8, y + 8, 56, 56))
                if rnd.random() < 0.07:                                 # marca "¬" del suelo
                    m = tuple(min(255, c + 22) for c in body)
                    pygame.draw.rect(cv, m, (x + 24, y + 24, 24, 8))
                    pygame.draw.rect(cv, m, (x + 40, y + 24, 8, 24))
        if self.d["carpet"]:                                            # alfombra real hasta la reja
            gold, red, mid = (136, 96, 46), (88, 49, 60), (142, 62, 72)
            pygame.draw.rect(cv, gold, (568, 48, 144, 704))
            pygame.draw.rect(cv, red, (576, 48, 128, 704))
            for y in range(48, 752, 32):
                pygame.draw.rect(cv, mid, (632, y, 16, 16))
        cv.set_clip(None)
        return pygame.transform.scale(cv, (VIEW_W, VIEW_H))
