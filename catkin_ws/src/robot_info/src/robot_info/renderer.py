"""Rutinas de dibujo de UMBRAL: fuentes, texto y piezas de interfaz (sin variables globales)."""
import math
import os

import pygame

from .settings import *  # noqa: F401,F403  (constantes y paleta)

_FONT_FILES = {"pix": "PressStart2P-Regular.ttf", "mono": "RobotoMono.ttf", "ui": "Inter.ttf"}


class Renderer(object):
    """Dibuja texto y elementos de interfaz. Las cachés de fuentes y textos viven en la instancia."""

    def __init__(self):
        self._font_cache = {}
        self._text_cache = {}



    def font(self, kind, size, bold=False):
        key = (kind, size, bold)
        if key not in self._font_cache:
            path = os.path.join(ASSETS, "fonts", _FONT_FILES[kind])
            try:
                f = pygame.font.Font(path, size)
            except Exception:
                f = pygame.font.SysFont("couriernew" if kind != "ui" else "arial", size)
            f.set_bold(bold)
            self._font_cache[key] = f
        return self._font_cache[key]

    def text(self, surf, s, kind, size, color, pos, anchor="topleft", bold=False, alpha=None):
        """Dibuja texto (con caché) y devuelve su rectángulo."""
        key = (kind, size, bold, s, color)
        img = self._text_cache.get(key)
        if img is None:
            if len(self._text_cache) > 600:
                self._text_cache.clear()
            img = self.font(kind, size, bold).render(s, False if kind == "pix" else True, color)
            self._text_cache[key] = img
        if alpha is not None:
            img = img.copy()
            img.set_alpha(alpha)
        r = img.get_rect(**{anchor: pos})
        surf.blit(img, r)
        return r

    def wrap(self, s, kind, size, maxw, bold=False):
        f = self.font(kind, size, bold)
        lines, cur = [], ""
        for word in s.split():
            test = (cur + " " + word).strip()
            if f.size(test)[0] <= maxw:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        return lines

    def draw_panel(self, surf, rect, fill=C_PANEL, border=C_BORDER, width=1):
        pygame.draw.rect(surf, fill, rect)
        if width:
            pygame.draw.rect(surf, border, rect, width)

    def draw_diamond(self, surf, c, s, color=C_GOLD):
        cx, cy = c
        pts = [(cx, cy - s), (cx + s, cy), (cx, cy + s), (cx - s, cy)]
        pygame.draw.polygon(surf, color, pts, max(2, s // 4))
        inner = [(cx, cy - s // 3), (cx + s // 3, cy), (cx, cy + s // 3), (cx - s // 3, cy)]
        pygame.draw.polygon(surf, color, inner)

    def draw_torch(self, surf, assets, x, y, t):
        pygame.draw.rect(surf, (128, 88, 46), (x - 2, y + 8, 5, 18))
        flame = assets.get("fireball", 3)
        bob = int(math.sin(t * 9 + x) * 2)
        surf.blit(flame, flame.get_rect(midbottom=(x, y + 12 + bob)))

    def keycap(self, surf, label, x, y, h=36, minw=38, size=15):
        f = self.font("mono", size, True)
        w = max(minw, f.size(label)[0] + 24)
        pygame.draw.rect(surf, (22, 24, 33), (x, y + 3, w, h), border_radius=6)
        pygame.draw.rect(surf, C_BTN, (x, y, w, h), border_radius=6)
        pygame.draw.rect(surf, C_BORDER, (x, y, w, h), 1, border_radius=6)
        self.text(surf, label, "mono", size, C_CREAM, (x + w // 2, y + h // 2), "center", True)
        return w

    def draw_bar(self, surf, title_right=None, title_left="U / UMBRAL"):
        pygame.draw.rect(surf, C_DEEP, (0, 0, W, 64))
        self.text(surf, title_left, "ui", 16, C_PURPLE_L, (40, 32), "midleft", True)
        if title_right:
            self.text(surf, title_right, "mono", 13, C_DIM, (W - 40, 33), "midright")

    def draw_footer(self, surf, right=""):
        pygame.draw.rect(surf, C_DEEP, (0, 736, W, 64))
        x = 32
        for key, label in (("WASD", "Mover"), ("J", "Girar ↺"), ("L", "Girar ↻"), ("K", "Disparar"), ("Esc", "Pausa")):
            x += self.keycap(surf, key, x, 750, 34) + 10
            r = self.text(surf, label, "ui", 15, C_MUTED, (x, 767), "midleft")
            x = r.right + 18
        if right:
            self.text(surf, right, "ui", 14, C_DIM, (W - 32, 768), "midright")

    def draw_button(self, surf, rect, label, tag="", selected=False, disabled=False, gold=False):
        rect = pygame.Rect(rect)
        if selected:
            pygame.draw.rect(surf, C_PURPLE_BTN, rect)
            pygame.draw.rect(surf, C_PURPLE_L, rect, 3)
            col = C_CREAM
            label = "›  " + label
        else:
            pygame.draw.rect(surf, C_BTN if not disabled else C_BG, rect)
            pygame.draw.rect(surf, C_BORDER, rect, 1)
            col = C_CREAM if not disabled else C_DIM
        self.text(surf, label, "ui", 19, col, (rect.x + 20, rect.centery), "midleft", True)
        if tag:
            self.text(surf, tag, "mono", 13, C_PURPLE_L if selected else C_DIM, (rect.right - 20, rect.centery), "midright")

    def draw_pillar(self, surf, r):
        pygame.draw.rect(surf, (18, 20, 26), r.move(8, 8))
        pygame.draw.rect(surf, C_STONE, r)
        pygame.draw.rect(surf, (98, 104, 118), (r.x, r.y, r.w, 6))
        inner = r.inflate(-26, -26).move(0, 3)
        pygame.draw.rect(surf, C_STONE_D, inner)
        pygame.draw.rect(surf, C_FLOOR, inner, 2)

    def draw_crown(self, surf, cx, y, s=1):
        gold, dark = C_GOLD, (130, 88, 40)
        pts = [(cx - 32 * s, y + 44 * s), (cx - 32 * s, y + 8 * s), (cx - 16 * s, y + 24 * s), (cx, y),
               (cx + 16 * s, y + 24 * s), (cx + 32 * s, y + 8 * s), (cx + 32 * s, y + 44 * s)]
        pygame.draw.polygon(surf, gold, pts)
        pygame.draw.polygon(surf, C_DEEP, pts, 4)
        pygame.draw.rect(surf, dark, (cx - 28 * s, y + 34 * s, 56 * s, 6 * s))

    def draw_block(self, surf, r, biome):
        """Bloque de muro con la paleta del fondo (muros de varias celdas)."""
        pygame.draw.rect(surf, (12, 13, 18), r.move(6, 6))
        pygame.draw.rect(surf, biome.wall, r)
        pygame.draw.rect(surf, biome.hi, (r.x, r.y, r.w, 5))
        for x in range(r.x + CELL, r.right - 4, CELL):
            pygame.draw.rect(surf, biome.grout, (x - 1, r.y + 5, 2, r.h - 5))
        pygame.draw.rect(surf, biome.grout, r, 2)

    def draw_welcome(self, s, assets, t, name=None, username=None):
        """Fase 1 · Welcome: espera los datos del jugador y, al recibirlos, lo saluda por su nombre."""
        s.fill(C_BG)
        a = assets
        self.draw_bar(s, "01 / BIENVENIDA")
        self.text(s, "DUNGEON ARCADE / FANTASÍA OSCURA", "mono", 14, C_PURPLE, (80, 193), "midleft")
        self.text(s, "UMBRAL", "pix", 62, C_CREAM, (80, 236), "topleft")
        self.text(s, "CRÓNICAS DE LA CRIPTA", "mono", 17, C_PURPLE_L, (80, 355), "midleft")
        pygame.draw.rect(s, C_PURPLE, (80, 391, 64, 4))
        if name:
            first = name.split()[0]
            self.text(s, "¡Hola, %s!" % first, "ui", 30, C_CREAM, (80, 436), "midleft", True)
            self.text(s, "Datos de usuario recibidos · @%s" % username, "ui", 18, C_MUTED, (80, 474), "midleft")
        else:
            dots = "." * (1 + int(t * 2) % 3)
            self.text(s, "Esperando datos del jugador%s" % dots, "ui", 23, C_MUTED, (80, 438), "midleft")
            self.text(s, "Ejecuta info_user_node en otra terminal.", "ui", 18, C_DIM, (80, 472), "midleft")
        blink = int(t * 2) % 2 == 0
        label = "›  PULSA CUALQUIER TECLA" if name else "›  ESPERANDO AL JUGADOR"
        bw = self.font("mono", 18, True).size(label)[0] + 52        # el cartel se ajusta al texto
        pygame.draw.rect(s, (27, 24, 52), (80, 513, bw, 64))
        pygame.draw.rect(s, C_PURPLE if (blink and name) else C_PURPLE_BTN, (80, 513, bw, 64), 2)
        self.text(s, label, "mono", 18, C_PURPLE_L, (80 + bw // 2, 545), "center", True)
        self.text(s, "Se juega con el teclado de la ventana de control", "ui", 14, C_DIM, (80, 613), "midleft")
        # escena: arco, escaleras y héroe
        pygame.draw.rect(s, C_PANEL, (660, 574, 620, 162))
        pygame.draw.rect(s, (22, 24, 33), (660, 64, 620, 510))
        pygame.draw.rect(s, C_STONE, (804, 148, 264, 40))
        pygame.draw.rect(s, C_STONE_D, (780, 188, 312, 328))
        for yy in range(200, 516, 40):
            pygame.draw.line(s, C_BG, (780, yy), (820, yy), 2)
            pygame.draw.line(s, C_BG, (1052, yy), (1092, yy), 2)
        pygame.draw.rect(s, C_DEEP, (820, 228, 232, 288))
        pygame.draw.rect(s, (42, 28, 72), (860, 244, 152, 272))
        self.draw_diamond(s, (936, 182), 17)
        for i, (xx, w) in enumerate(((760, 420), (740, 460), (720, 500), (700, 540), (680, 580))):
            pygame.draw.rect(s, (62, 67, 78) if i % 2 == 0 else C_STONE, (xx, 516 + i * 14, w, 14))
        self.draw_torch(s, a, 728, 290, t)
        self.draw_torch(s, a, 1140, 290, t)
        hero = a.get("player_idle", 12)
        pygame.draw.rect(s, C_DEEP, (898, 600, 104, 14))
        s.blit(hero, hero.get_rect(midbottom=(950, 604)))
        self.text(s, "VERSIÓN 1.0", "mono", 12, C_DIM, (1169, 692), "midright")
        self.draw_footer(s, "Pulsa una tecla en la ventana de control" if name else "")

    def draw_final(self, s, assets, t, user, final, score, sel, published):
        """Fase 3 · Final: puntuación final, datos del jugador, resultado publicado y opciones."""
        s.fill(C_BG)
        a = assets
        f = final
        self.draw_bar(s, "03 / FINAL")
        pygame.draw.rect(s, C_STONE_D, (158, 404, 236, 32))
        pygame.draw.rect(s, C_FLOOR, (182, 436, 188, 16))
        defeat = f.get("cause", "none") != "none" and f.get("hp", 1) <= 0
        hero = a.get("player_hurt" if defeat else "player_idle", 12)
        s.blit(hero, hero.get_rect(midbottom=(276, 420)))
        why = {"spikes": "Los pinchos te alcanzaron.", "projectile": "Un proyectil te alcanzó.",
               "contact": "Los monstruos te alcanzaron.", "veneno": "El veneno te consumió.",
               "fuego": "Las llamas te alcanzaron.", "runa": "Una runa explotó bajo tus pies.",
               "sierra": "Una sierra te alcanzó."}.get(f.get("cause"), "")
        self.text(s, why if defeat else "Partida terminada por el jugador.", "ui", 18, C_MUTED, (276, 530), "center")
        self.text(s, "La cripta recuerda cada intento.", "ui", 18, C_MUTED, (276, 560), "center")
        self.text(s, "FASE 3 · FINAL", "mono", 13, C_PURPLE, (528, 133), "midleft", True)
        self.text(s, "GAME OVER", "pix", 34, C_CREAM, (528, 156), "topleft")
        self.text(s, "Gracias por jugar, %s." % user["name"].split()[0], "ui", 20, C_MUTED, (528, 220), "midleft")
        self.draw_panel(s, (528, 258, 656, 175), C_PANEL, (142, 62, 72) if defeat else (140, 100, 46), 1)
        self.text(s, "SCORE", "mono", 13, C_MUTED, (552, 290), "midleft")
        self.text(s, fmt_int(score), "mono", 54, C_CREAM if defeat else C_GOLD, (552, 344), "midleft", True)
        self.text(s, "Username: %s · Age: %d" % (user["username"], user["age"]), "ui", 16, C_CREAM, (552, 398), "midleft")
        self.text(s, "%s · Tiempo %s" % (f.get("label", ""), fmt_time(f.get("time", 0))), "ui", 15, C_MUTED, (552, 420), "midleft")
        msg = "Result published · /result_information" if published else "Publicando el resultado..."
        self.text(s, msg, "mono", 13, C_GOLD if published else C_DIM, (528, 469), "midleft", True)
        self.draw_button(s, (528, 506, 560, 56), "Jugar de nuevo", "ENTER", sel == 0)
        self.draw_button(s, (528, 576, 560, 56), "Salir", "ESC", sel == 1)
        self.text(s, "El resultado final lo recibe result_game_node.", "ui", 13, C_DIM, (528, 667), "midleft")
        self.draw_footer(s, "↑ ↓ Seleccionar · Enter Confirmar (ventana de control)")
