"""Sesión de juego de UMBRAL: máquina de estados (menú, ranuras, partida, comerciante, fin de bloque...)."""
import json
import math
import os
import random
import time

import pygame

from .engine import Player, Room
from .settings import *  # noqa: F401,F403


class GameSession(object):
    """Reglas y pantallas de UMBRAL (menú, ranuras, partida, comerciante...).

    No lee el teclado: el nodo del juego le entrega las órdenes recibidas por /keyboard_control,
    ya traducidas, con press() (órdenes de un solo golpe) y set_held() (órdenes mantenidas).
    """

    def __init__(self, screen, assets, biomes, sfx, ui, username, mode=DEFAULT_DIFFICULTY):
        self.screen = screen
        self.mode = mode               # dificultad de la partida (la fija GAME_NODE desde el servicio /difficulty)
        self.assets = assets
        self.biomes = biomes
        self.sfx = sfx
        self.ui = ui
        self.username = username
        self.state = "menu"
        self.t = 0.0
        self.sel = 0
        self.player = None
        self.room = None
        self.snapshot = None
        self.pause_sub = None          # None | "confirm"
        self.modal = None              # confirmación de salida en el menú
        self.howto_from = "menu"
        self.reward_opts = []
        self.shop = []
        self.shop_msg = ""
        self.shop_visits = 0
        self.final = {}
        self.fade = 0.0
        self.run_seed = 1
        self.slot = 0                  # ranura activa (0..2)
        self.slot_mode = "new"         # "new" | "load"
        self.held = frozenset()        # órdenes mantenidas: UP DOWN LEFT RIGHT SHOOT
        self.ended = None              # None mientras se juega; dict(reason=...) al terminar
        self.save_dir, self.save_prefix = self._find_save_dir(username)
        self.slots = [None] * NUM_SLOTS
        self.refresh_slots()
        self.go("menu", 1)

    # -- guardado y carga (3 ranuras) -----------------------------------------
    @staticmethod
    def _find_save_dir(username):
        """Partidas de cada jugador en ~/.ros/robot_info (o $ROS_HOME); si no se puede, en la carpeta del usuario."""
        safe = "".join(c for c in username if c.isalnum() or c in "_-") or "player"
        home = os.environ.get("ROS_HOME", os.path.join(os.path.expanduser("~"), ".ros"))
        for base in (os.path.join(home, "robot_info"), os.path.expanduser("~")):
            try:
                os.makedirs(base, exist_ok=True)
                probe = os.path.join(base, ".umbral_probe")
                with open(probe, "w") as f:
                    f.write("x")
                os.remove(probe)
                return base, "savegame_%s_" % safe
            except OSError:
                continue
        return None, None

    def slot_path(self, i):
        return os.path.join(self.save_dir, f"{self.save_prefix}{i + 1}.json") if self.save_dir else None

    def read_slot(self, i):
        """Devuelve la partida de la ranura i ya validada, o None si está vacía o dañada."""
        path = self.slot_path(i)
        if not path or not os.path.exists(path):
            return None
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            if d["version"] not in (1, SAVE_VERSION):
                return None
            level = d["level"] if "level" in d else d["room"]          # la versión 1 usaba "room"
            seed, visits = d["seed"], d["shop_visits"]
            if not all(isinstance(v, int) and not isinstance(v, bool) for v in (level, seed, visits)):
                return None
            if not (1 <= level <= 100000 and 0 <= visits <= 1000):
                return None
            return dict(level=level, seed=seed, visits=visits, saved=str(d.get("saved", "")),
                        player=Player.from_dict(d["player"]))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def refresh_slots(self):
        self.slots = [self.read_slot(i) for i in range(NUM_SLOTS)]

    @property
    def has_save(self):
        return any(self.slots)

    def write_save(self, level):
        """Punto de control en la ranura activa (escritura atómica para no corromper el archivo)."""
        path = self.slot_path(self.slot)
        if not path:
            return False
        data = dict(version=SAVE_VERSION, level=level, seed=self.run_seed, shop_visits=self.shop_visits,
                    saved=time.strftime("%d/%m/%Y %H:%M"), player=self.player.to_dict())
        try:
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, path)
            return True
        except OSError:
            return False

    def delete_save(self, slot=None):
        i = self.slot if slot is None else slot
        try:
            path = self.slot_path(i)
            if path and os.path.exists(path):
                os.remove(path)
        except OSError:
            pass
        self.slots[i] = None

    def load_game(self, i):
        sv = self.read_slot(i)
        if not sv:
            self.slots[i] = None
            return False
        self.slot = i
        self.player, self.run_seed, self.shop_visits = sv["player"], sv["seed"], sv["visits"]
        self.start_room(sv["level"])
        return True

    # -- utilidades -----------------------------------------------------------
    def go(self, state, sel=0):
        self.state = state
        if state in ("menu", "slots"):
            self.refresh_slots()
            if state == "menu" and sel == 1 and not self.has_save:
                sel = 0
        self.sel = sel
        self.t = 0.0

    def new_game(self, slot=None):
        if slot is not None:
            self.slot = slot
        self.player = Player()
        self.shop_visits = 0
        self.run_seed = random.randrange(1, 1 << 30)     # semilla: mismas salas al cargar
        self.start_room(1)

    def start_room(self, n):
        self.room = Room(n, self.player, self.assets, self.sfx, self.run_seed, self.biomes, self.ui, self.mode)
        self.write_save(n)                                # punto de control
        self.fade = 0.4
        self.go("play")

    # -- entrada: órdenes que llegan del nodo de control por /keyboard_control ---
    def press(self, cmd):
        """Orden de un solo golpe (al pulsar la tecla): UP DOWN LEFT RIGHT CONFIRM BACK DELETE AIM_LEFT AIM_RIGHT."""
        if self.ended is None:
            getattr(self, "cmd_" + self.state)(cmd)

    def set_held(self, held):
        """Órdenes que siguen mantenidas este fotograma (movimiento y disparo continuos)."""
        self.held = frozenset(held)

    def end(self, reason):
        """Marca el fin de la partida; el nodo del juego lo detecta y pasa a la fase Final."""
        if self.ended is None:
            if reason != "defeat":
                self.final = self._summary(False)
            self.ended = dict(reason=reason)

    def final_score(self):
        """Puntuación final: la de la última partida jugada (0 si no se llegó a jugar)."""
        return max(0, self.player.score) if self.player is not None else 0

    # -- teclas por estado ----------------------------------------------------
    @staticmethod
    def _dir(cmd):
        return {"UP": "up", "DOWN": "down", "LEFT": "left", "RIGHT": "right"}.get(cmd)

    @staticmethod
    def _ok(cmd):
        return cmd == "CONFIRM"

    def cmd_menu(self, cmd):
        d = self._dir(cmd)
        if self.modal:
            if d in ("left", "right", "up", "down"):
                self.modal["sel"] = 1 - self.modal["sel"]
                self.sfx.play("select")
            elif self._ok(cmd):
                yes = self.modal["sel"] == 1
                self.modal = None
                if yes:
                    self.end("quit")
            elif cmd == "BACK":
                self.modal = None
            return
        items = [0, 1, 2, 3] if self.has_save else [0, 2, 3]       # "Continuar" sólo si hay alguna partida
        if d in ("up", "down"):
            i = items.index(self.sel) if self.sel in items else 0
            self.sel = items[(i + (1 if d == "down" else -1)) % len(items)]
            self.sfx.play("select")
        elif self._ok(cmd):
            self.sfx.play("ok")
            if self.sel in (0, 1):
                self.slot_mode = "new" if self.sel == 0 else "load"
                used = [i for i, sv in enumerate(self.slots) if sv]
                free = [i for i, sv in enumerate(self.slots) if not sv]
                pick = (free or [0])[0] if self.sel == 0 else used[0]
                self.go("slots", pick)
            elif self.sel == 2:
                self.howto_from = "menu"
                self.go("howto")
            elif self.sel == 3:
                self.modal = {"kind": "quit", "sel": 0}

    def cmd_slots(self, cmd):
        d = self._dir(cmd)
        if self.modal:
            if d in ("left", "right", "up", "down"):
                self.modal["sel"] = 1 - self.modal["sel"]
                self.sfx.play("select")
            elif self._ok(cmd):
                kind, yes = self.modal["kind"], self.modal["sel"] == 1
                self.modal = None
                if yes and kind == "overwrite":
                    self.new_game(self.sel)
                elif yes and kind == "delete":
                    self.delete_save(self.sel)
                    self.sfx.play("deny")
                    if self.slot_mode == "load" and not self.has_save:
                        self.go("menu", 0)
            elif cmd == "BACK":
                self.modal = None
            return
        if d in ("left", "right"):
            self.sel = (self.sel + (1 if d == "right" else -1)) % NUM_SLOTS
            self.sfx.play("select")
        elif self._ok(cmd):
            sv = self.slots[self.sel]
            if self.slot_mode == "new":
                if sv:
                    self.modal = {"kind": "overwrite", "sel": 0}
                else:
                    self.sfx.play("ok")
                    self.new_game(self.sel)
            elif sv:
                self.sfx.play("ok")
                self.load_game(self.sel)
            else:
                self.sfx.play("deny")
        elif cmd == "DELETE" and self.slots[self.sel]:
            self.modal = {"kind": "delete", "sel": 0}
        elif cmd == "BACK":
            self.go("menu", 0 if self.slot_mode == "new" else 1)

    def cmd_howto(self, cmd):
        if cmd == "BACK":
            if self.howto_from == "pause":
                self.go("pause", 1)
            else:
                self.go("menu", 2)

    def cmd_play(self, cmd):
        p = self.player
        if cmd == "AIM_LEFT":
            p.aim = (p.aim - 1) % 8          # J: gira a la izquierda (antihorario)
        elif cmd == "AIM_RIGHT":
            p.aim = (p.aim + 1) % 8          # L: gira a la derecha (horario)
        elif cmd == "BACK":
            self.snapshot = self.screen.copy()
            self.pause_sub = None
            self.sfx.play("pause")
            self.go("pause", 0)

    def cmd_pause(self, cmd):
        d = self._dir(cmd)
        if self.pause_sub == "confirm":
            if d in ("left", "right", "up", "down"):
                self.sel = 1 - self.sel
                self.sfx.play("select")
            elif self._ok(cmd):
                if self.sel == 1:
                    self.go("menu", 1)       # el punto de control ya está guardado
                else:
                    self.pause_sub = None
                    self.sel = 2
            elif cmd == "BACK":
                self.pause_sub = None
                self.sel = 2
            return
        if cmd == "BACK":
            self.state = "play"
        elif d in ("up", "down"):
            self.sel = (self.sel + (1 if d == "down" else -1)) % 3
            self.sfx.play("select")
        elif self._ok(cmd):
            self.sfx.play("ok")
            if self.sel == 0:
                self.state = "play"
            elif self.sel == 1:
                self.howto_from = "pause"
                self.go("howto")
            else:
                self.pause_sub = "confirm"
                self.sel = 0

    def cmd_reward(self, cmd):
        d = self._dir(cmd)
        n = len(self.reward_opts)
        if d in ("left", "right"):
            self.sel = (self.sel + (1 if d == "right" else -1)) % n
            self.sfx.play("select")
        elif self._ok(cmd):
            self.player.apply(self.reward_opts[self.sel])
            self.sfx.play("ok")
            if self.room.n % 3 == 0:                 # comerciante cada 3 niveles
                self.open_shop()
            else:
                self.after_shop()

    def cmd_merchant(self, cmd):
        d = self._dir(cmd)
        if d in ("left", "right"):
            self.sel = (self.sel + (1 if d == "right" else -1)) % len(self.shop)
            self.sfx.play("select")
        elif self._ok(cmd):
            item = self.shop[self.sel]
            u = UPGRADES[item["key"]]
            if item["bought"]:
                self.shop_msg = f"{u['name']}: ya lo has comprado en esta visita."
                self.sfx.play("deny")
            elif not self.player.can_take(item["key"]):
                self.shop_msg = f"{u['name']}: no se puede mejorar más. No se ha realizado ninguna compra."
                self.sfx.play("deny")
            elif self.player.coins < item["price"]:
                self.shop_msg = (f"{u['name']}: saldo insuficiente · {self.player.coins} / {item['price']} "
                                 f"monedas. No se ha realizado ninguna compra.")
                self.sfx.play("deny")
            else:
                self.player.coins -= item["price"]      # las monedas se gastan; la puntuación no cambia
                self.player.apply(item["key"])
                item["bought"] = True
                self.shop_msg = f"Comprado: {u['name']} · −{item['price']} monedas."
                self.sfx.play("potion")
        elif cmd == "BACK":
            self.sfx.play("ok")
            self.after_shop()

    def cmd_block(self, cmd):
        d = self._dir(cmd)
        if d in ("left", "right", "up", "down"):
            self.sel = 1 - self.sel
            self.sfx.play("select")
        elif self._ok(cmd):
            self.sfx.play("ok")
            if self.sel == 0:
                self.start_room(self.room.n + 1)
            else:
                self.write_save(self.room.n + 1)         # guarda al inicio del bloque siguiente
                self.go("menu", 1)

    def cmd_victory(self, cmd):
        d = self._dir(cmd)
        if d in ("up", "down"):
            self.sel = 1 - self.sel
            self.sfx.play("select")
        elif self._ok(cmd):
            self.sfx.play("ok")
            if self.sel == 0:
                self.start_room(CAMPAIGN_LEVELS + 1)      # modo infinito: niveles aleatorios y cada vez más duros
            else:
                self.go("menu", 1)                        # ya se guardó al ganar
        elif cmd == "BACK":
            self.go("menu", 1)

    # -- transiciones ---------------------------------------------------------
    def open_reward(self):
        pool = [k for k in UPGRADES if self.player.can_take(k)]
        self.reward_opts = random.sample(pool, min(3, len(pool)))
        self.go("reward", 0)

    def open_shop(self):
        v = self.shop_visits
        if v < len(SHOP_STOCK):
            keys = SHOP_STOCK[v]
        else:                                             # a partir de la tercera visita, oferta variable
            keys = random.sample(list(UPGRADES), 3)
        mult = 1 + 0.12 * max(0, v - 1)                  # los precios suben con el tiempo
        self.shop = [dict(key=k, price=int(round(UPGRADES[k]["price"] * mult / 5.0)) * 5, bought=False) for k in keys]
        self.shop_visits += 1
        self.shop_msg = ""
        self.go("merchant", 0)

    def after_shop(self):
        L = self.room.n
        if L in (BLOCK_LEVELS, 2 * BLOCK_LEVELS):         # fin de bloque: continuar o guardar y salir
            self.go("block", 0)
        else:
            self.start_room(L + 1)

    def _summary(self, won):
        """Resumen de la partida para las pantallas finales y para el nodo del juego."""
        p, room = self.player, self.room
        if p is None or room is None:
            return dict(won=False, score=0, level=0, label="Sin partida", rooms_done=0, coins=0, time=0.0,
                        hp=0, max_hp=START_HP, kills=0, items=0, enemy_pts=0, room_pts=0, item_pts=0,
                        penalty=0, taken=[], cause="none")
        return dict(won=won, score=p.score, level=room.n, label=level_label(room.info),
                    rooms_done=p.rooms_done, coins=p.coins, time=p.time, hp=p.hp, max_hp=p.max_hp,
                    kills=p.kills, items=p.items, enemy_pts=p.enemy_pts, room_pts=p.room_pts,
                    item_pts=p.item_pts, penalty=p.penalty, taken=list(p.taken), cause=room.cause)

    def finish(self, won):
        self.final = self._summary(won)
        if won:
            self.write_save(CAMPAIGN_LEVELS + 1)         # campaña completada: se guarda al empezar el modo infinito
            self.sfx.play("win")
            self.go("victory", 0)
        else:
            self.delete_save()                           # derrota: se borra la ranura (muerte permanente)
            self.end("defeat")

    # -- actualización --------------------------------------------------------
    def update(self, dt):
        self.t += dt
        self.fade = max(0.0, self.fade - dt)
        if self.state != "play" or self.ended is not None:
            return
        h = self.held
        mx = ("RIGHT" in h) - ("LEFT" in h)
        my = ("DOWN" in h) - ("UP" in h)
        res = self.room.update(dt, (mx, my), "SHOOT" in h)
        if res == "dead":
            self.finish(False)
        elif res == "door":
            if self.room.n == CAMPAIGN_LEVELS:
                self.finish(True)
            else:
                self.sfx.play("ok")
                self.open_reward()

    # -- dibujo ---------------------------------------------------------------
    def draw(self):
        s = self.screen
        s.fill(C_BG)
        getattr(self, "draw_" + self.state)(s)
        if self.fade > 0:
            ov = pygame.Surface((W, H))
            ov.set_alpha(int(255 * self.fade / 0.4))
            s.blit(ov, (0, 0))

    # ---- HUD ----
    def draw_hud(self, s):
        p, r = self.player, self.room
        pygame.draw.rect(s, C_DEEP, (0, 0, W, 84))
        pygame.draw.line(s, C_BTN, (0, 84), (W, 84))
        self.ui.text(s, "VIDA", "mono", 12, C_MUTED, (32, 42), "midleft", True)
        hx = 74
        for i in range(p.max_hp):
            img = self.assets.get("heart", 4)
            if i >= p.hp:
                img = img.copy()
                img.set_alpha(55)
            s.blit(img, (hx + i * 34, 31))
        self.ui.text(s, f"{p.hp}/{p.max_hp}", "mono", 13, C_MUTED, (hx + p.max_hp * 34 + 6, 42), "midleft")
        inf = r.info
        title = f"ABISMO • NIVEL {r.n}" if inf["endless"] else \
            f"{BIOMES[inf['biome']]['short']} • SALA {inf['local']:02d} / {BLOCK_LEVELS:02d}"
        self.ui.text(s, title, "ui", 17, C_CREAM, (W // 2, 32), "center", True)
        n = r.alive()
        sub = "Sala limpia: cruza la puerta" if r.cleared and self.state == "play" else \
            f"{n} enemigo{'s' if n != 1 else ''} restante{'s' if n != 1 else ''}"
        self.ui.text(s, sub, "ui", 13, C_MUTED, (W // 2, 55), "center")
        s.blit(self.assets.get("coin", 4), (966, 30))
        self.ui.text(s, f"{p.coins:03d}", "mono", 23, C_GOLD, (998, 42), "midleft", True)
        self.ui.text(s, "PUNTUACIÓN", "mono", 11, C_MUTED, (1068, 28), "midleft")
        self.ui.text(s, f"{max(0, p.score):04d}", "mono", 24, C_CREAM, (1068, 52), "midleft", True)
        pygame.draw.rect(s, (22, 24, 33), (1172, 25, 76, 38), border_radius=5)
        pygame.draw.rect(s, C_BTN, (1172, 22, 76, 38), border_radius=5)
        self.ui.text(s, "Esc", "mono", 15, C_CREAM, (1210, 41), "center", True)

    def draw_side_panel(self, s):
        p, r = self.player, self.room
        info = r.info
        x = 1000
        num = f"{r.n}" if info["endless"] else f"{info['local']:02d}"
        self.ui.text(s, f"{num} / {info['name'].upper()}", "mono", 13, C_PURPLE, (x, 194), "midleft", True)
        y = 228
        for line in self.ui.wrap(info["title"], "ui", 32, 250, True):
            self.ui.text(s, line, "ui", 32, C_CREAM, (x, y), "topleft", True)
            y += 42
        if r.n == 1:
            y += 8
            for line in self.ui.wrap("Derrota a los 4 enemigos. La reja se abrirá al limpiar la sala.", "ui", 16, 250):
                self.ui.text(s, line, "ui", 16, C_MUTED, (x, y))
                y += 24
            pygame.draw.line(s, C_BORDER, (x, 408), (1248, 408))
            self.ui.draw_panel(s, (x, 432, 248, 158), (30, 26, 52), C_PURPLE_BTN, 1)
            self.ui.text(s, "APUNTA ANTES DE DISPARAR", "mono", 11, C_PURPLE, (x + 16, 452), "midleft", True)
            self.ui.keycap(s, "J", x + 16, 474, 36, 36)
            self.ui.keycap(s, "L", x + 68, 474, 36, 36)
            self.ui.keycap(s, "K", x + 120, 474, 36, 36)
            self.ui.text(s, "Gira ↺ con J y ↻ con L.", "ui", 15, C_MUTED, (x + 16, 534))
            self.ui.text(s, "Dispara con K.", "ui", 15, C_MUTED, (x + 16, 558))
            s.blit(pygame.transform.scale(self.assets.get("spikes", 1), (36, 12)), (x, 618))
            self.ui.text(s, "Evita los pinchos", "ui", 15, C_RED, (x + 48, 624), "midleft")
        else:
            y += 16
            level = "MODERADO" if r.n <= 5 else "ELEVADO" if r.n <= 18 else "EXTREMO"
            self.ui.draw_panel(s, (x, y, 248, 104), (58, 26, 30), C_RED, 1)
            self.ui.text(s, f"PELIGRO {level}", "mono", 11, C_RED, (x + 16, y + 20), "midleft", True)
            self.ui.text(s, f"{r.total_enemies} enemigos · {r.n_walls} muros", "ui", 15, C_CREAM, (x + 16, y + 46), "midleft")
            self.ui.text(s, info["news"], "ui", 15, C_CREAM, (x + 16, y + 72), "midleft")
            y += 128
            pygame.draw.line(s, C_BORDER, (x, y), (1248, y))
            y += 28
            self.ui.text(s, "MEJORAS ACTIVAS", "mono", 11, C_MUTED, (x, y), "midleft", True)
            y += 28
            act = p.active_list()
            if not act:
                self.ui.text(s, "Ninguna todavía", "ui", 15, C_DIM, (x, y), "midleft")
            for i, a in enumerate(act[:5]):
                if i == 0:
                    self.ui.draw_diamond(s, (x + 12, y), 10)
                    self.ui.text(s, a, "ui", 15, C_GOLD, (x + 34, y), "midleft")
                else:
                    self.ui.text(s, a, "ui", 15, C_CREAM, (x, y), "midleft")
                y += 26 if i else 30
        if r.n == 1:
            return
        nxt = -(-r.n // 3) * 3
        tip = "Último nivel de la campaña." if r.n == CAMPAIGN_LEVELS else f"Comerciante tras el nivel {nxt}."
        self.ui.text(s, tip, "ui", 14, C_MUTED, (x, 612), "topleft")
        hint = ("Vence al jefe para abrir la puerta." if r.info["boss"] else
                ("Esquiva los proyectiles rojos.", "Evita charcos y esporas.", "Cuidado con llamas y runas.")[r.info["biome"]])
        self.ui.text(s, hint, "ui", 14, C_MUTED, (x, 636), "topleft")

    def draw_play(self, s):
        self.room.draw(s, self.t)
        self.draw_side_panel(s)
        self.draw_hud(s)
        hint = "Cruza la puerta abierta para continuar." if self.room.cleared \
            else "Elimina a todos los enemigos para abrir la puerta."
        self.ui.draw_footer(s, hint)

    # ---- Bienvenida ----
    # ---- Menú ----
    def draw_menu(self, s):
        a = self.assets
        self.ui.draw_bar(s, "02 / MENÚ PRINCIPAL")
        self.ui.text(s, "CRÓNICAS DE LA CRIPTA", "mono", 13, C_PURPLE, (48, 173), "midleft")
        self.ui.text(s, "UMBRAL", "pix", 30, C_CREAM, (48, 198), "topleft")
        self.ui.text(s, "Entra. Sobrevive. Cruza el último umbral.", "ui", 18, C_MUTED, (48, 260), "midleft")
        n_saved = sum(1 for x in self.slots if x)
        cont_tag = f"{n_saved} / {NUM_SLOTS} PARTIDAS" if n_saved else "SIN PARTIDA"
        items = [("Nueva partida", "ENTER", False), ("Continuar", cont_tag, not n_saved),
                 ("Cómo jugar", "", False), ("Salir del juego", "", False)]
        for i, (lab, tag, dis) in enumerate(items):
            show = tag if (i == 1 or i == self.sel) else ""
            self.ui.draw_button(s, (48, 300 + i * 70, 400, 58), lab, show,
                        selected=(i == self.sel and not self.modal), disabled=dis)
        if not self.save_dir:
            self.ui.text(s, "No se puede guardar en esta carpeta.", "ui", 14, C_RED, (48, 605), "midleft")
            self.ui.text(s, "Nueva partida comienza en la sala 01.", "ui", 14, C_DIM, (48, 627), "midleft")
        elif n_saved:
            self.ui.text(s, f"{n_saved} de {NUM_SLOTS} ranuras con partida guardada.", "ui", 14, C_MUTED, (48, 605), "midleft")
            self.ui.text(s, "Continuar te deja elegir la ranura.", "ui", 14, C_DIM, (48, 627), "midleft")
        else:
            self.ui.text(s, "No hay partidas guardadas.", "ui", 14, C_DIM, (48, 605), "midleft")
            self.ui.text(s, f"Hay {NUM_SLOTS} ranuras: eliges una al empezar.", "ui", 14, C_DIM, (48, 627), "midleft")
        self.draw_mini_room(s, pygame.Rect(552, 150, 620, 390))
        self.ui.text(s, "LA CRIPTA Y MÁS ALLÁ", "mono", 14, C_PURPLE, (552, 572), "midleft", True)
        self.ui.text(s, "3 bloques · 27 niveles · Comerciante cada 3 niveles", "ui", 14, C_MUTED, (1172, 572), "midright")
        self.ui.text(s, "Recoge monedas, elige mejoras y vence al Rey del umbral.", "ui", 17, C_MUTED, (552, 614), "midleft")
        self.ui.text(s, "Después, el abismo: niveles sin fin, cada vez más duros.", "ui", 17, C_MUTED, (552, 640), "midleft")
        self.ui.draw_footer(s, "↑ ↓ Seleccionar · Enter Confirmar")
        if self.modal:
            self.draw_modal(s, "¿SALIR?", "Se cerrará UMBRAL.", ("Cancelar", "Sí, salir"), self.modal["sel"])

    def draw_mini_room(self, s, r):
        a = self.assets
        pygame.draw.rect(s, C_DEEP, r)
        pygame.draw.rect(s, C_BORDER, r, 2)
        inner = r.inflate(-24, -24)
        floor = pygame.Surface(inner.size)
        t = pygame.transform.scale(a.floor_tiles[1], (44, 44))
        for yy in range(0, inner.h, 44):
            for xx in range(0, inner.w, 44):
                floor.blit(t, (xx, yy))
        s.blit(floor, inner)
        pygame.draw.rect(s, C_STONE_D, (inner.x, inner.y, inner.w, 24))
        pygame.draw.rect(s, C_STONE_D, (inner.x, inner.y, 12, inner.h))
        pygame.draw.rect(s, C_STONE_D, (inner.right - 12, inner.y, 12, inner.h))
        pygame.draw.rect(s, C_STONE_D, (inner.x, inner.bottom - 22, inner.w, 22))
        door = pygame.transform.scale(a.door_open, (96, 96)).subsurface((0, 0, 96, 44))
        s.blit(door, (inner.centerx - 48, inner.y - 4))
        self.ui.draw_torch(s, a, inner.x + 56, inner.y + 52, self.t)
        self.ui.draw_torch(s, a, inner.right - 56, inner.y + 52, self.t)
        self.ui.draw_pillar(s, pygame.Rect(inner.centerx - 86, inner.y + 150, 64, 64))
        self.ui.draw_pillar(s, pygame.Rect(inner.centerx + 22, inner.y + 150, 64, 64))
        sk = a.get("skeleton", 6)
        s.blit(sk, sk.get_rect(midbottom=(inner.x + 130, inner.y + 262)))
        ac = a.get("acolyte", 6)
        s.blit(ac, ac.get_rect(midbottom=(inner.right - 100, inner.y + 262)))
        pl = a.get("player_idle", 6)
        s.blit(pl, pl.get_rect(midbottom=(inner.centerx, inner.bottom - 40)))

    def draw_modal(self, s, title, body, labels, sel):
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 170))
        s.blit(ov, (0, 0))
        r = pygame.Rect(0, 0, 520, 250)
        r.center = (W // 2, H // 2)
        self.ui.draw_panel(s, r, C_PANEL, C_BORDER, 2)
        self.ui.text(s, title, "pix", 20, C_CREAM, (r.centerx, r.y + 56), "center")
        self.ui.text(s, body, "ui", 16, C_MUTED, (r.centerx, r.y + 104), "center")
        for i, lab in enumerate(labels):
            b = pygame.Rect(r.x + 30 + i * 240, r.bottom - 82, 220, 48)
            self.ui.draw_button(s, b, lab, "", selected=(i == sel))

    # ---- Cómo jugar ----
    def draw_howto(self, s):
        a = self.assets
        self.ui.draw_bar(s, "03 / CÓMO JUGAR")
        self.ui.text(s, "ANTES DE CRUZAR", "mono", 13, C_PURPLE, (48, 105), "midleft")
        self.ui.text(s, "DOMINA EL UMBRAL", "pix", 32, C_CREAM, (48, 128), "topleft")
        self.ui.text(s, "Muévete y apunta por separado. No hay disparo automático.", "ui", 18, C_MUTED, (48, 192), "midleft")
        rows = [(["W", "A", "S", "D"], "Moverse · También con las flechas",
                 "Esquiva monstruos, muros y trampas. El personaje siempre permanece visible."),
                (["J", "L"], "Girar el puntero ↺ ↻",
                 "J gira 45° a la izquierda y L a la derecha. Moverte no cambia el apuntado."),
                (["K"], "Disparar",
                 "Mantén K para repetir el disparo según tu cadencia. Los muros bloquean los proyectiles."),
                (["Esc"], "Pausar / Reanudar",
                 "En los menús: ↑ ↓ o ← → para elegir; Enter para confirmar; Esc para volver.")]
        for i, (keys, title, desc) in enumerate(rows):
            y = 230 + i * 123
            self.ui.draw_panel(s, (48, y, 704, 113), C_PANEL, C_PANEL, 0)
            x = 68
            for k in keys:
                x += self.ui.keycap(s, k, x, y + 38, 38, 40, 14) + 6
            self.ui.text(s, title, "ui", 19, C_CREAM, (282, y + 33), "midleft", True)
            for j, line in enumerate(self.ui.wrap(desc, "ui", 15, 440)):
                self.ui.text(s, line, "ui", 15, C_MUTED, (282, y + 62 + j * 21), "midleft")
        self.ui.draw_panel(s, (780, 230, 452, 442), C_PANEL, C_BORDER, 1)
        s.blit(a.get("player_shoot", 5), (808, 252))
        self.ui.text(s, "Tú eres la luz", "ui", 20, C_CREAM, (900, 280), "midleft", True)
        self.ui.text(s, "púrpura de la cripta.", "ui", 20, C_CREAM, (900, 308), "midleft", True)
        blocks = [("01  Limpia la sala", C_PURPLE_L,
                   "Elimina a todos los enemigos para abrir la puerta y elegir una mejora."),
                  ("02  Cuida tu vida", C_RED,
                   "Cada impacto quita 1 corazón y 60 puntos. Con 0 corazones termina la partida."),
                  ("03  Mejora y avanza", C_GOLD,
                   "Las monedas compran mejoras. La puntuación mide tu logro: no se gasta.")]
        y = 356
        for title, col, desc in blocks:
            self.ui.text(s, title, "ui", 19, col, (804, y), "midleft", True)
            for j, line in enumerate(self.ui.wrap(desc, "ui", 15, 400)):
                self.ui.text(s, line, "ui", 15, C_MUTED, (804, y + 34 + j * 21), "midleft")
            y += 104
        right = "Esc Volver a la pausa" if self.howto_from == "pause" else "Esc Volver al menú"
        self.ui.draw_footer(s, right)

    # ---- Pausa ----
    def draw_pause(self, s):
        if self.snapshot:
            s.blit(self.snapshot, (0, 0))
        ov = pygame.Surface((W, 652), pygame.SRCALPHA)
        ov.fill((9, 11, 16, 205))
        s.blit(ov, (0, 85))
        p, r = self.player, self.room
        r_ = pygame.Rect(380, 138, 520, 538)
        self.ui.draw_panel(s, r_, C_PANEL, C_BORDER, 2)
        self.ui.text(s, "TIEMPO DETENIDO", "mono", 12, C_PURPLE, (416, 183), "midleft")
        self.ui.text(s, "PAUSA", "pix", 34, C_CREAM, (416, 208), "topleft")
        self.ui.text(s, "Respira. La cripta puede esperar.", "ui", 18, C_MUTED, (416, 271), "midleft")
        self.ui.text(s, f"{level_label(r.info)} · {p.hp} corazones · {p.coins} monedas", "ui", 15, C_MUTED, (416, 320), "midleft")
        self.ui.text(s, "Tu progreso sigue intacto al reanudar.", "ui", 15, C_MUTED, (416, 342), "midleft")
        labels = [("Reanudar partida", "ESC"), ("Ver controles", ""), ("Guardar y salir al menú", "")]
        for i, (lab, tag) in enumerate(labels):
            self.ui.draw_button(s, (416, 380 + i * 70, 448, 56), lab, tag,
                        selected=(i == self.sel and self.pause_sub is None))
        if self.save_dir:
            self.ui.text(s, f"Se guarda en la ranura {self.slot + 1} al empezar cada nivel.", "ui", 13, C_DIM, (416, 610), "midleft")
            self.ui.text(s, f"Al salir volverás al inicio del nivel {r.n}.", "ui", 13, C_DIM, (416, 630), "midleft")
        else:
            self.ui.text(s, "No se puede guardar en esta carpeta.", "ui", 13, C_RED, (416, 610), "midleft")
            self.ui.text(s, "Si sales, se perderá la partida actual.", "ui", 13, C_RED, (416, 630), "midleft")
        self.draw_hud(s)
        self.ui.draw_footer(s, "↑ ↓ Seleccionar · Enter Confirmar · Esc Reanudar")
        if self.pause_sub == "confirm":
            body = f"Volverás al inicio del nivel {r.n} al continuar." if self.save_dir else "No se podrá guardar: se perderá la partida."
            self.draw_modal(s, "¿SALIR?", body, ("Cancelar", "Guardar y salir"), self.sel)

    # ---- Recompensa ----
    def draw_icon(self, s, key, center, big=True):
        a = self.assets
        cx, cy = center
        if key == "dano":
            self.ui.draw_diamond(s, (cx, cy), 26)
        elif key == "cadencia":
            img = a.get("arrow", 6)
            s.blit(img, img.get_rect(center=center))
        elif key == "velocidad":
            img = a.get("player_walk", 6)
            s.blit(img, img.get_rect(center=center))
        elif key == "vida":
            img = a.get("heart", 8)
            s.blit(img, img.get_rect(center=center))
        elif key == "cura":
            img = a.get("potion", 6)
            s.blit(img, img.get_rect(center=(cx - 24, cy)))
            s.blit(img, img.get_rect(center=(cx + 24, cy)))
        else:
            img = a.get("arrow", 5)
            s.blit(img, img.get_rect(center=(cx, cy - 16)))
            s.blit(img, img.get_rect(center=(cx, cy + 16)))

    def draw_reward(self, s):
        p, r = self.player, self.room
        self.draw_hud(s)
        self.ui.text(s, f"SALA {r.n:02d} COMPLETADA • +{PTS_ROOM} PUNTOS", "mono", 13, C_PURPLE, (64, 126), "midleft")
        self.ui.text(s, "ELIGE TU PODER", "pix", 34, C_CREAM, (64, 148), "topleft")
        self.ui.text(s, "Solo una mejora. Su efecto dura hasta el final de esta partida.", "ui", 18, C_MUTED, (64, 213), "midleft")
        self.ui.text(s, "MONEDAS RECOGIDAS", "mono", 11, C_MUTED, (1216, 152), "midright")
        self.ui.text(s, f"+{r.coins_collected}", "mono", 30, C_GOLD, (1216, 182), "midright", True)
        for i, key in enumerate(self.reward_opts):
            u = UPGRADES[key]
            x = 64 + i * 395
            w = 370 if i == 0 else 366
            sel = i == self.sel
            card = pygame.Rect(x, 250, w, 343)
            self.ui.draw_panel(s, card, (45, 36, 64) if sel else C_PANEL, C_PURPLE if sel else C_BORDER, 3 if sel else 1)
            pygame.draw.rect(s, C_DEEP, (x + 24, 274, w - 48, 88))
            self.draw_icon(s, key, (card.centerx, 318))
            self.ui.text(s, u["name"], "ui", 23, C_CREAM, (x + 24, 394), "midleft", True)
            self.ui.text(s, u["stat"], "ui", 18, C_GOLD, (x + 24, 440), "midleft", True)
            for j, line in enumerate(self.ui.wrap(u["desc"], "ui", 15, w - 48)):
                self.ui.text(s, line, "ui", 15, C_MUTED, (x + 24, 480 + j * 21), "midleft")
            b = pygame.Rect(x + 24, 527, w - 48, 42)
            pygame.draw.rect(s, C_PURPLE_BTN, b)
            self.ui.text(s, "Seleccionada · Enter" if sel else "Elegir mejora", "ui", 15, C_CREAM, b.center, "center", True)
        key = self.reward_opts[self.sel]
        self.ui.text(s, f"Seleccionada: {UPGRADES[key]['name']} · {p.preview(key)}", "ui", 16, C_PURPLE_L, (64, 646), "midleft")
        b = pygame.Rect(860, 617, 356, 58)
        pygame.draw.rect(s, C_PURPLE_BTN, b)
        pygame.draw.rect(s, C_PURPLE_L, b, 2)
        dest = "al comerciante" if r.n % 3 == 0 else f"al nivel {r.n + 1}"
        self.ui.text(s, f"Confirmar y pasar {dest}", "ui", 17, C_CREAM, (b.x + 20, b.centery), "midleft", True)
        self.ui.text(s, "ENTER", "mono", 12, C_PURPLE_L, (b.right - 16, b.centery), "midright")
        self.ui.draw_footer(s, "← → Elegir · Enter Confirmar · La partida permanece detenida")

    # ---- Comerciante ----
    def draw_merchant(self, s):
        a = self.assets
        p, r = self.player, self.room
        self.draw_hud(s)
        self.ui.text(s, f"REFUGIO • TRAS EL NIVEL {r.n}", "mono", 13, C_PURPLE, (40, 122), "midleft")
        self.ui.text(s, "EL CAMBISTA", "pix", 34, C_CREAM, (40, 144), "topleft")
        self.ui.text(s, "Las monedas se gastan. Tu puntuación permanece intacta.", "ui", 18, C_MUTED, (40, 209), "midleft")
        self.ui.draw_panel(s, (40, 242, 264, 200), C_PANEL, C_BORDER, 1)
        pygame.draw.rect(s, C_DEEP, (41, 243, 262, 198))
        pygame.draw.rect(s, C_STONE, (70, 358, 204, 52))
        pygame.draw.rect(s, (98, 104, 118), (70, 358, 204, 6))
        pygame.draw.rect(s, C_STONE_D, (82, 372, 180, 8))
        m = a.get("merchant", 7)
        s.blit(m, m.get_rect(midbottom=(172, 362)))
        c = a.get("coin", 4)
        s.blit(c, c.get_rect(midbottom=(104, 358)))
        po = a.get("potion", 4)
        s.blit(po, po.get_rect(midbottom=(240, 358)))
        self.ui.text(s, "«El oro pesa menos", "ui", 19, C_GOLD, (40, 470), "midleft")
        self.ui.text(s, "que un corazón perdido.»", "ui", 19, C_GOLD, (40, 496), "midleft")
        self.ui.text(s, "SALDO DISPONIBLE", "mono", 11, C_MUTED, (40, 535), "midleft")
        self.ui.text(s, f"{p.coins} monedas", "mono", 36, C_GOLD, (40, 581), "midleft")
        for i, item in enumerate(self.shop):
            u = UPGRADES[item["key"]]
            x = 328 + i * 310
            card = pygame.Rect(x, 242, 293, 342)
            sel = i == self.sel
            self.ui.draw_panel(s, card, (45, 36, 64) if sel else C_PANEL, C_PURPLE if sel else C_BORDER, 3 if sel else 1)
            pygame.draw.rect(s, C_DEEP, (x + 24, 266, 245, 88))
            self.draw_icon(s, item["key"], (card.centerx, 310))
            self.ui.text(s, u["name"], "ui", 22, C_CREAM, (x + 24, 386), "midleft", True)
            self.ui.text(s, u["stat"], "ui", 17, C_GOLD, (x + 24, 430), "midleft", True)
            desc = u["desc"]
            if item["key"] == "multi":
                desc = f"Dispara {min(MAX_MULTI, p.multi + 1)} proyectiles a la vez."
            short = item["price"] - p.coins
            if short > 0 and not item["bought"]:
                desc += f" Te faltan {short} monedas."
            for j, line in enumerate(self.ui.wrap(desc, "ui", 14, 245)):
                self.ui.text(s, line, "ui", 14, C_MUTED, (x + 24, 462 + j * 20), "midleft")
            b = pygame.Rect(x + 24, 518, 245, 44)
            ok = (p.coins >= item["price"]) and p.can_take(item["key"]) and not item["bought"]
            pygame.draw.rect(s, C_PURPLE_BTN if ok else (37, 41, 54), b)
            if item["bought"]:
                label = "Comprado"
            elif not p.can_take(item["key"]):
                label = "Ya al máximo"
            elif ok:
                label = f"Comprar · {item['price']} monedas"
            else:
                label = f"{item['price']} monedas · Saldo insuficiente"
            self.ui.text(s, label, "ui", 14, C_CREAM if ok else C_DIM, b.center, "center", True)
        box = pygame.Rect(40, 621, 1200, 82)
        self.ui.draw_panel(s, box, (38, 30, 24), (120, 90, 46), 1)
        msg = self.shop_msg or "Elige un objeto con ← →. Enter compra. Esc para continuar."
        self.ui.text(s, msg, "ui", 16, C_GOLD, (58, 662), "midleft")
        b = pygame.Rect(942, 633, 280, 58)
        self.ui.draw_panel(s, b, C_BTN, C_BORDER, 1)
        self.ui.text(s, f"Continuar · Nivel {r.n + 1}", "ui", 17, C_CREAM, (b.x + 20, b.centery), "midleft", True)
        self.ui.text(s, "ESC", "mono", 12, C_PURPLE_L, (b.right - 16, b.centery), "midright")
        self.ui.draw_footer(s, f"← → Seleccionar · Enter Comprar · Esc Continuar al nivel {r.n + 1}")

    # ---- Final ----
    def draw_victory(self, s):
        a = self.assets
        f = self.final
        self.ui.draw_bar(s, "10 / VICTORIA")
        pygame.draw.rect(s, (30, 27, 25), (150, 252, 200, 184))
        pygame.draw.rect(s, (140, 96, 46), (172, 274, 156, 154), 4)
        self.ui.draw_crown(s, 250, 214)
        for dx, dy in ((120, 284), (376, 284), (120, 394), (376, 394)):
            pygame.draw.rect(s, C_GOLD, (dx, dy, 8, 8))
        pygame.draw.rect(s, C_STONE, (140, 436, 220, 24))
        hero = a.get("player_idle", 12)
        s.blit(hero, hero.get_rect(midbottom=(250, 436)))
        self.ui.text(s, "EL REY HA CAÍDO", "mono", 14, C_GOLD, (250, 523), "center", True)
        self.ui.text(s, "Veintisiete puertas después,", "ui", 19, C_MUTED, (250, 575), "center")
        self.ui.text(s, "tu luz sigue encendida.", "ui", 19, C_MUTED, (250, 602), "center")
        self.ui.text(s, "CAMPAÑA COMPLETADA · 27 / 27", "mono", 13, C_PURPLE, (484, 147), "midleft")
        self.ui.text(s, "HAS CRUZADO", "pix", 34, C_CREAM, (484, 168), "topleft")
        self.ui.text(s, "El último umbral se abre para ti.", "ui", 20, C_MUTED, (484, 235), "midleft")
        self.ui.draw_panel(s, (484, 268, 716, 138), C_PANEL, (140, 100, 46), 1)
        self.ui.text(s, "PUNTUACIÓN FINAL", "mono", 13, C_MUTED, (508, 300), "midleft")
        self.ui.text(s, fmt_int(f["score"]), "mono", 54, C_GOLD, (508, 352), "midleft", True)
        self.ui.text(s, f"Tiempo {fmt_time(f['time'])}", "ui", 17, C_CREAM, (1176, 306), "midright")
        self.ui.text(s, f"Vida final {f['hp']} / {f['max_hp']}", "ui", 17, C_MUTED, (1176, 337), "midright")
        self.ui.text(s, f"{f['coins']} monedas", "ui", 17, C_GOLD, (1176, 368), "midright")
        self.ui.text(s, f"{f['kills']} enemigos · {f['rooms_done']} niveles · {f['items']} objetos",
             "ui", 15, C_MUTED, (484, 438), "midleft")
        eq = (f"{fmt_int(f['enemy_pts'])} + {fmt_int(f['room_pts'])} + {fmt_int(f['item_pts'])} "
              f"− {fmt_int(f['penalty'])} = {fmt_int(f['score'])} puntos")
        self.ui.text(s, eq, "ui", 13, C_DIM, (484, 464), "midleft")
        names = " · ".join(UPGRADE_WORD[k] for k in f["taken"]) or "ninguna"
        self.ui.text(s, f"Mejoras: {names}", "ui", 15, C_PURPLE_L, (484, 505), "midleft")
        self.ui.draw_button(s, (484, 536, 600, 56), "Seguir jugando · modo infinito", "ENTER", self.sel == 0)
        self.ui.draw_button(s, (484, 606, 600, 56), "Guardar y volver al menú", "ESC", self.sel == 1)
        self.ui.text(s, f"Partida guardada en la ranura {self.slot + 1}: el modo infinito empieza en el nivel 28.", "ui", 13, C_DIM,
             (484, 677), "midleft")
        self.ui.draw_footer(s, "↑ ↓ Seleccionar · Enter Confirmar · Esc Guardar y salir")

    # ---- Selección de ranura ----
    def draw_slots(self, s):
        a = self.assets
        new = self.slot_mode == "new"
        self.ui.draw_bar(s, "02 / RANURAS DE PARTIDA")
        self.ui.text(s, "NUEVA PARTIDA" if new else "CONTINUAR", "mono", 13, C_PURPLE, (64, 126), "midleft")
        self.ui.text(s, "ELIGE UNA RANURA", "pix", 34, C_CREAM, (64, 148), "topleft")
        self.ui.text(s, f"Hay {NUM_SLOTS} ranuras. La partida se guarda sola al empezar cada nivel.", "ui", 18, C_MUTED, (64, 213), "midleft")
        for i in range(NUM_SLOTS):
            sv = self.slots[i]
            x = 64 + i * 395
            w = 370 if i == 0 else 366
            sel = i == self.sel and not self.modal
            card = pygame.Rect(x, 250, w, 380)
            self.ui.draw_panel(s, card, (45, 36, 64) if sel else C_PANEL, C_PURPLE if sel else C_BORDER, 3 if sel else 1)
            self.ui.text(s, f"RANURA {i + 1}", "mono", 13, C_PURPLE_L if sel else C_PURPLE, (x + 24, 280), "midleft", True)
            if sv is None:
                self.ui.text(s, "VACÍA", "pix", 26, C_DIM, (card.centerx, 400), "center")
                self.ui.text(s, "Sin partida guardada.", "ui", 16, C_DIM, (card.centerx, 450), "center")
                label = "Empezar aquí" if new else "Vacía"
            else:
                pl, info = sv["player"], level_info(sv["level"])
                lines = ["Abismo", f"Nivel {info['L']}"] if info["endless"] else \
                    [BIOMES[info["biome"]]["name"], f"Sala {info['local']:02d} / {BLOCK_LEVELS:02d}"]
                self.ui.text(s, lines[0], "ui", 22, C_CREAM, (x + 24, 318), "midleft", True)
                self.ui.text(s, lines[1], "ui", 17, C_MUTED, (x + 24, 346), "midleft")
                tag = "MODO INFINITO" if info["endless"] else f"BLOQUE {info['biome'] + 1} / 3 · NIVEL {info['L']} / {CAMPAIGN_LEVELS}"
                self.ui.text(s, tag, "mono", 12, C_GOLD, (x + 24, 378), "midleft", True)
                for h in range(pl.max_hp):
                    img = a.get("heart", 3)
                    if h >= pl.hp:
                        img = img.copy()
                        img.set_alpha(55)
                    s.blit(img, (x + 24 + h * 28, 400))
                s.blit(a.get("coin", 3), (x + 24, 436))
                self.ui.text(s, f"{pl.coins}", "mono", 18, C_GOLD, (x + 52, 446), "midleft", True)
                self.ui.text(s, f"Puntos {fmt_int(pl.score)}", "ui", 16, C_CREAM, (x + 130, 446), "midleft")
                self.ui.text(s, f"Tiempo {fmt_time(pl.time)}", "ui", 15, C_MUTED, (x + 24, 480), "midleft")
                self.ui.text(s, f"Guardada {sv['saved']}" if sv["saved"] else "", "ui", 13, C_DIM, (x + 24, 506), "midleft")
                label = "Sobrescribir" if new else "Continuar"
                if new:
                    self.ui.text(s, "Se perderá esta partida", "ui", 13, C_RED, (x + 24, 530), "midleft")
            b = pygame.Rect(x + 24, 566, w - 48, 42)
            enabled = new or sv is not None
            pygame.draw.rect(s, C_PURPLE_BTN if enabled else C_BTN, b)
            self.ui.text(s, label if not sel else f"{label} · Enter", "ui", 15, C_CREAM if enabled else C_DIM, b.center, "center", True)
        self.ui.text(s, "← → Elegir · Enter Confirmar · Supr Borrar partida · Esc Volver", "ui", 14, C_DIM, (64, 665), "midleft")
        self.ui.draw_footer(s, "← → Elegir ranura")
        if self.modal:
            if self.modal["kind"] == "overwrite":
                self.draw_modal(s, "¿SOBRESCRIBIR?", f"Se perderá la partida de la ranura {self.sel + 1}.", ("Cancelar", "Sí, empezar"), self.modal["sel"])
            else:
                self.draw_modal(s, "¿BORRAR?", f"Se borrará la partida de la ranura {self.sel + 1}.", ("Cancelar", "Sí, borrar"), self.modal["sel"])

    # ---- Fin de bloque ----
    def draw_block(self, s):
        a = self.assets
        self.draw_hud(s)
        L = self.room.n
        b = (L - 1) // BLOCK_LEVELS
        nxt = BIOMES[b + 1]["name"]
        pygame.draw.rect(s, (30, 27, 25), (150, 230, 240, 220))
        pygame.draw.rect(s, (140, 96, 46), (172, 252, 196, 176), 4)
        chest = a.get("prop_cofre", 12)
        s.blit(chest, chest.get_rect(center=(270, 340)))
        pygame.draw.rect(s, C_STONE, (140, 450, 260, 24))
        self.ui.text(s, f"BLOQUE {b + 1} COMPLETADO", "mono", 13, C_PURPLE, (484, 150), "midleft", True)
        self.ui.text(s, "BLOQUE SUPERADO", "pix", 30, C_CREAM, (484, 172), "topleft")
        self.ui.text(s, f"Dejas atrás: {BIOMES[b]['name']}.", "ui", 20, C_MUTED, (484, 236), "midleft")
        self.ui.draw_panel(s, (484, 268, 716, 150), C_PANEL, (140, 100, 46), 1)
        self.ui.text(s, "SIGUIENTE BLOQUE", "mono", 13, C_MUTED, (508, 298), "midleft")
        self.ui.text(s, nxt, "ui", 30, C_GOLD, (508, 338), "midleft", True)
        self.ui.text(s, f"Niveles {L + 1} al {L + BLOCK_LEVELS} · más peligros y enemigos nuevos.", "ui", 16, C_CREAM, (508, 380), "midleft")
        p = self.player
        self.ui.text(s, f"Puntuación {fmt_int(p.score)} · {p.coins} monedas · {p.hp}/{p.max_hp} corazones", "ui", 15, C_MUTED, (484, 450), "midleft")
        self.ui.draw_button(s, (484, 490, 600, 56), "Continuar al bloque siguiente", "ENTER", self.sel == 0)
        self.ui.draw_button(s, (484, 560, 600, 56), "Guardar y volver al menú", "", self.sel == 1)
        self.ui.text(s, f"Se guarda en la ranura {self.slot + 1} al inicio del siguiente bloque.", "ui", 13, C_DIM, (484, 632), "midleft")
        self.ui.draw_footer(s, "↑ ↓ Seleccionar · Enter Confirmar")
