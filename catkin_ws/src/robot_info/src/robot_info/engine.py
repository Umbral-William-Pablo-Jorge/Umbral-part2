"""Reglas del mundo de UMBRAL: jugador, enemigos, trampas, generador de mazmorras y salas."""
import math
import random

import pygame

from .settings import *  # noqa: F401,F403


SHAPES = {   # rectángulos (dx, dy, ancho, alto) en celdas de 48 px
    "single": [(0, 0, 1, 1)],
    "h2": [(0, 0, 2, 1)], "v2": [(0, 0, 1, 2)],
    "h3": [(0, 0, 3, 1)], "v3": [(0, 0, 1, 3)],
    "L": [(0, 0, 1, 2), (1, 1, 1, 1)],
    "L2": [(0, 0, 2, 1), (0, 1, 1, 1)],
    "T": [(0, 0, 3, 1), (1, 1, 1, 1)],
}
# celdas que siempre quedan libres: acceso a la puerta (arriba) y salida del jugador (abajo)
FORBID = {(c, r) for c in range(7, 12) for r in range(0, 3)} | {(c, r) for c in range(7, 12) for r in range(8, 10)}
START_CELL = (9, 9)


def _cells(rects, cx, cy):
    return {(cx + dx + i, cy + dy + j) for dx, dy, w, h in rects for i in range(w) for j in range(h)}


def _all_connected(blocked):
    """Todas las celdas libres deben poder alcanzarse desde la salida del jugador."""
    free = {(c, r) for c in range(GCOLS) for r in range(GROWS)} - blocked
    if START_CELL not in free:
        return False
    seen, stack = {START_CELL}, [START_CELL]
    while stack:
        c, r = stack.pop()
        for nb in ((c + 1, r), (c - 1, r), (c, r + 1), (c, r - 1)):
            if nb in free and nb not in seen:
                seen.add(nb)
                stack.append(nb)
    return len(seen) == len(free)


def cell_rect(cx, cy, w=1, h=1):
    return pygame.Rect(GRID_X0 + cx * CELL, GRID_Y0 + cy * CELL, w * CELL, h * CELL)


def gen_walls(budget, complexity, rnd, halo=1):
    """Piezas de muro (celdas de 48 px). 'complexity' sube la proporción de barras, L y T;
    'halo' deja uno o dos huecos libres entre piezas para que quepan los enemigos grandes."""
    names = list(SHAPES)
    c = complexity
    weights = {"single": 5, "h2": 3, "v2": 3, "h3": 3 * c, "v3": 3 * c, "L": 3 * c, "L2": 3 * c, "T": 2 * c}
    blocked, halo_cells, pieces = set(), set(), []
    for _ in range(600):
        if len(blocked) >= budget:
            break
        name = rnd.choices(names, [weights[k] for k in names])[0]
        cx, cy = rnd.randrange(GCOLS), rnd.randrange(GROWS)
        cells = _cells(SHAPES[name], cx, cy)
        if any(not (0 <= a < GCOLS and 0 <= b < GROWS) for a, b in cells):
            continue
        if cells & FORBID or cells & halo_cells or not _all_connected(blocked | cells):
            continue
        blocked |= cells
        halo_cells |= {(a + i, b + j) for a, b in cells for i in range(-halo, halo + 1) for j in range(-halo, halo + 1)}
        pieces.append(dict(name=name, cells=cells,
                           rects=[cell_rect(cx + dx, cy + dy, w, h) for dx, dy, w, h in SHAPES[name]]))
    return pieces


def hazard_plan(info):
    l, b = info["local"], info["biome"]
    if info["boss"]:
        return dict(spike=0, veneno=0, vent=0, runa=0, sierra=0)
    if info["endless"]:
        d = info["depth"]
        return dict(spike=min(5, 2 + d // 6), veneno=min(4, d // 5), vent=min(4, d // 5),
                    runa=min(4, 1 + d // 6), sierra=min(3, d // 8))
    if b == 0:
        return dict(spike=1 + min(4, l // 2), veneno=0, vent=0, runa=0, sierra=0 if l < 4 else 1 if l < 8 else 2)
    if b == 1:
        return dict(spike=1 + l // 5, veneno=2 + l // 3, vent=0, runa=l // 3, sierra=1 if l >= 7 else 0)
    return dict(spike=1 + l // 4, veneno=0, vent=1 + l // 3, runa=1 + l // 4, sierra=(l >= 3) + (l >= 7))


class Trap:
    """Trampa con estados activo/inactivo: charco de veneno, respiradero de fuego, runa explosiva, sierra."""
    SIZE = {"veneno": (52, 40), "vent": (44, 44), "runa": (48, 48), "sierra": (48, 48)}
    CAUSE = {"veneno": "veneno", "vent": "fuego", "runa": "runa", "sierra": "sierra"}

    def __init__(self, kind, rect, phase=0.0, path=None):
        self.kind = kind
        self.rect = rect
        self.t = phase
        self.path = path                     # sierra: (inicio, fin) del recorrido
        self.pos = [float(rect.centerx), float(rect.centery)]
        self.dir = 1
        self.dmg = False                     # ¿hace daño ahora?
        self.on = False                      # ¿se dibuja el sprite activo?
        self.fired = False

    def update(self, dt, room):
        self.t += dt
        k = self.kind
        if k == "veneno":
            ph = self.t % 4.5
            self.dmg = ph < 2.5
            self.on = self.dmg or (ph >= 4.0 and int(self.t * 12) % 2 == 0)     # parpadea antes de activarse
        elif k == "vent":
            ph = self.t % 4.6
            self.dmg = 3.2 <= ph < 4.4
            self.on = self.dmg or (2.6 <= ph < 3.2 and int(self.t * 14) % 2 == 0)
        elif k == "runa":
            ph = self.t % 5.0
            armed = 3.0 <= ph < 4.0
            self.on = armed and int(self.t * (7 if ph < 3.6 else 16)) % 2 == 0
            if ph < 1.0:
                self.fired = False
            if ph >= 4.0 and not self.fired:
                self.fired = True
                room.explode(self.rect.centerx, self.rect.centery, 66)
        else:                                 # sierra: se mueve 4 s (activa) y se detiene 1,5 s (inactiva)
            ph = self.t % 5.5
            self.dmg = self.on = ph < 4.0
            if self.dmg:
                (x0, y0), (x1, y1) = self.path
                L = math.hypot(x1 - x0, y1 - y0) or 1
                self.pos[0] += (x1 - x0) / L * 100 * dt * self.dir
                self.pos[1] += (y1 - y0) / L * 100 * dt * self.dir
                t = ((self.pos[0] - x0) * (x1 - x0) + (self.pos[1] - y0) * (y1 - y0)) / (L * L)
                if t >= 1 or t <= 0:
                    self.dir *= -1
                    t = min(1, max(0, t))
                    self.pos = [x0 + (x1 - x0) * t, y0 + (y1 - y0) * t]

    def hits(self, prect):
        if not self.dmg:
            return False
        if self.kind == "veneno":
            return self.rect.inflate(-6, -6).colliderect(prect)
        if self.kind == "vent":
            return self.rect.inflate(0, 26).move(0, -12).colliderect(prect)
        if self.kind == "sierra":
            cx, cy = self.pos
            nx, ny = min(max(cx, prect.left), prect.right), min(max(cy, prect.top), prect.bottom)
            return math.hypot(cx - nx, cy - ny) < 23
        return False



# ----------------------------------------------------------------------------
# Entidades
# ----------------------------------------------------------------------------
class Player:
    """Jugador y estadísticas de la partida (se conservan entre salas)."""

    def __init__(self):
        self.max_hp = START_HP
        self.hp = START_HP
        self.coins = 0
        self.dmg_lv = self.rate_lv = self.speed_lv = 0
        self.multi = 1
        self.kills = self.items = self.rooms_done = 0
        self.enemy_pts = self.room_pts = self.item_pts = self.penalty = 0
        self.time = 0.0
        self.taken = []
        self.reset_position()

    @property
    def score(self):
        return self.enemy_pts + self.room_pts + self.item_pts - self.penalty

    @property
    def damage(self):
        return BASE_DAMAGE * (1 + 0.25 * self.dmg_lv)

    @property
    def rate(self):
        return BASE_RATE * (1 + 0.20 * self.rate_lv)

    @property
    def speed(self):
        return BASE_SPEED * (1 + 0.15 * self.speed_lv)

    FIELDS = ("max_hp", "hp", "coins", "dmg_lv", "rate_lv", "speed_lv", "multi", "kills", "items",
              "rooms_done", "enemy_pts", "room_pts", "item_pts", "penalty")

    def to_dict(self):
        d = {k: getattr(self, k) for k in self.FIELDS}
        d["time"] = round(self.time, 2)
        d["taken"] = list(self.taken)
        return d

    @classmethod
    def from_dict(cls, d):
        """Carga validando cada campo: un guardado corrupto lanza ValueError."""
        p = cls()
        for k in cls.FIELDS:
            v = d[k]
            if not isinstance(v, int) or isinstance(v, bool) or v < 0 or v > 10 ** 7:
                raise ValueError(k)
            setattr(p, k, v)
        if not (1 <= p.max_hp <= MAX_HP_CAP and 1 <= p.hp <= p.max_hp and 1 <= p.multi <= MAX_MULTI):
            raise ValueError("rangos")
        p.time = float(d["time"])
        p.taken = [k for k in d["taken"] if k in UPGRADES]
        return p

    def reset_position(self):
        self.x, self.y = PLAYER_START
        self.aim = 0                  # 0..7, pasos de 45° en sentido horario desde "arriba"
        self.cd = 0.0
        self.invuln = 0.0
        self.anim = 0.0
        self.moving = False
        self.facing = 1
        self.shoot_t = 0.0

    @property
    def rect(self):
        return pygame.Rect(self.x - 11, self.y - 13, 22, 34)

    def aim_vec(self):
        a = math.radians(self.aim * 45)
        return math.sin(a), -math.cos(a)

    def apply(self, key):
        if key == "dano":
            self.dmg_lv += 1
        elif key == "cadencia":
            self.rate_lv += 1
        elif key == "velocidad":
            self.speed_lv += 1
        elif key == "vida":
            self.max_hp = min(MAX_HP_CAP, self.max_hp + 1)
            self.hp = min(self.max_hp, self.hp + 1)
        elif key == "multi":
            self.multi = min(MAX_MULTI, self.multi + 1)
        elif key == "cura":
            self.hp = min(self.max_hp, self.hp + 2)
        if key not in self.taken:
            self.taken.append(key)

    def can_take(self, key):
        if key == "multi":
            return self.multi < MAX_MULTI
        if key == "vida":
            return self.max_hp < MAX_HP_CAP
        if key == "cura":
            return self.hp < self.max_hp
        if key == "cadencia":
            return self.rate_lv < 12
        if key == "velocidad":
            return self.speed_lv < 6
        return True

    def preview(self, key):
        if key == "dano":
            return f"Daño {fmt_num(self.damage)} → {fmt_num(BASE_DAMAGE * (1 + 0.25 * (self.dmg_lv + 1)))}"
        if key == "cadencia":
            return f"Cadencia {fmt_num(self.rate)} → {fmt_num(BASE_RATE * (1 + 0.2 * (self.rate_lv + 1)))} disparos/s"
        if key == "velocidad":
            return f"Velocidad {fmt_num(self.speed)} → {fmt_num(BASE_SPEED * (1 + 0.15 * (self.speed_lv + 1)))} px/s"
        if key == "vida":
            return f"Vida máxima {self.max_hp} → {min(MAX_HP_CAP, self.max_hp + 1)} (cura 1)"
        if key == "cura":
            return f"Vida {self.hp} → {min(self.max_hp, self.hp + 2)}"
        return f"Multidisparo {self.multi} → {min(MAX_MULTI, self.multi + 1)} proyectiles"

    def active_list(self):
        out = []
        if self.dmg_lv:
            out.append(f"Daño +{25 * self.dmg_lv}%")
        if self.rate_lv:
            out.append(f"Cadencia +{20 * self.rate_lv}%")
        if self.speed_lv:
            out.append(f"Velocidad +{15 * self.speed_lv}%")
        if self.max_hp > START_HP:
            out.append(f"Vida máxima +{self.max_hp - START_HP}")
        if self.multi > 1:
            out.append(f"Multidisparo +{self.multi - 1}")
        return out


class Enemy:
    def __init__(self, kind, x, y, L, elite=False, mode=DEFAULT_DIFFICULTY):
        d = ENEMY[kind]
        hpm, spm, fm = difficulty(L, mode)
        self.kind = kind
        self.elite = elite
        self.x, self.y = x, y
        w, h = d["size"]
        if elite:                        # gigante: +300 % de vida y mucho más grande
            w, h = int(w * 1.7), int(h * 1.7)
        self.w, self.h = w, h
        self.k = max(d["k"] + 1, round(d["k"] * 1.7)) if elite else d["k"]
        self.sprite = d["spr"]
        self.maxhp = d["hp"] * hpm * (4 if elite else 1)
        self.hp = self.maxhp
        self.speed = d["speed"] * spm
        self.coin = d["coin"]
        self.flash = 0.0
        self.anim = random.uniform(0, 6)
        self.phase = random.uniform(0, 6)
        self.side = random.choice((-1, 1))
        self.state = "move"
        self.st = 0.0
        self.aim = (0, 1)
        self.ref = (x, y)                # antiatasco: última posición de referencia
        self.ref_t = random.uniform(0, 1.5)
        self.unstick = 0.0
        self.ud = (0.0, 1.0)
        self.fm = fm
        base = {"skeleton": 2.4, "mushroom": 3.2, "golem": 3.4, "knight": 2.6, "spider": 2.2, "ghost": 3.2,
                "serpent": 2.6, "boss": 2.6, "archer": 2.2, "vine": 1.6, "beetle": 3.2, "gargoyle": 2.4, "toad": 2.6,
                "sepulturero": 3.0, "matriarca": 2.6}.get(kind, 2.9)
        self.cd = random.uniform(1.0, base) / fm
        self.base_cd = base / fm
        self.cd2 = 10.0                  # temporizador secundario (invocaciones del jefe)
        self.phase_i = 0
        self.dirv = (0, 0)
        self.atk = ""                    # ataque en curso (jefes)
        self.alt = False
        self.bursts = 0
        if kind in BOSSES:
            self.sprite = BOSS_SPR[kind][0]
        if kind == "mimic":
            self.state, self.cd = "dormant", 9.0     # se hace pasar por un cofre
        elif kind == "gargoyle":                       # alterna 5 s en movimiento y 5 s de piedra (inmune)
            self.state, self.st = random.choice(("stone", "move")), random.uniform(1.0, 5.0)
        elif kind == "hand":                           # empieza bajo tierra
            self.state, self.st = "move", random.uniform(0.4, 1.8)

    @property
    def rect(self):
        return pygame.Rect(self.x - self.w / 2, self.y - self.h / 2, self.w, self.h)

    @property
    def harmless(self):
        """Sin daño por contacto: mímico disfrazado, gárgola de piedra, mano bajo tierra."""
        k, st = self.kind, self.state
        return st in ("dormant", "reveal") or (k == "gargoyle" and st == "stone") or (k == "hand" and st in ("move", "wind"))

    @property
    def untargetable(self):
        return self.kind == "hand" and self.state in ("move", "wind")      # bajo tierra los disparos pasan de largo


class Projectile:
    def __init__(self, x, y, vx, vy, kind, damage=0.0, life=None, turn=0.0, owner=None):
        self.x, self.y = x, y
        self.owner = owner              # yoyó: quien lo lanzó (vuelve a su mano)
        self.heavy = False              # bala de jefe: quita 2 corazones
        self.phase = "out"
        self.home = (x, y)
        self.vx, self.vy = vx, vy
        self.kind = kind                # "player" | "arrow" | "orb" | "spore" | "rock" | "homing"
        self.damage = damage
        self.r = {"player": 6, "rock": 8, "yoyo": 8}.get(kind, 7)
        self.angle = -math.degrees(math.atan2(vy, vx))
        self.age = 0.0
        self.trail = []
        self.life = life
        self.turn = turn

    @property
    def rect(self):
        return pygame.Rect(self.x - self.r, self.y - self.r, self.r * 2, self.r * 2)


class Pickup:
    def __init__(self, kind, x, y, value=0):
        self.kind = kind                # "coin" | "potion"
        self.x, self.y = x, y
        self.value = value
        self.t = random.uniform(0, 6)
        self.spawn = 0.35

    @property
    def rect(self):
        return pygame.Rect(self.x - 14, self.y - 14, 28, 28)



# ----------------------------------------------------------------------------
# Sala: mundo de juego
# ----------------------------------------------------------------------------
class Room:
    def __init__(self, n, player, assets, sfx, seed, biomes, ui, mode=DEFAULT_DIFFICULTY):
        self.n = n
        self.mode = mode                # dificultad elegida en la fase 1 (easy | medium | hard)
        self.ui = ui
        self.seed = seed
        self.player = player
        self.assets = assets
        self.sfx = sfx
        self.info = info = level_info(n)
        self.biome = biomes[info["biome"]]
        rnd = random.Random(seed * 131 + n)
        self.pillars, self.slabs, self.props, self.n_walls = [], [], [], 0
        self._build_layout(rnd)
        self.spikes, self.traps = self._build_hazards(rnd)
        base = assets.get("spikes", 1)
        self.spike_imgs = [pygame.transform.scale(pygame.transform.rotate(base, 90) if s.h > s.w else base, s.size)
                           for s in self.spikes]
        self.enemies, self.projectiles, self.pickups = [], [], []
        self.particles, self.texts = [], []
        self.t = 0.0
        self.cleared = False
        self.door_anim = 0.0
        self.coins_collected = 0
        self.total_enemies = 0
        self.dead = False
        self.cause = "contact"
        self.shake = 0.0
        self.boss = None
        player.reset_position()
        player.invuln = 0.0
        self._spawn_enemies(rnd)
        if n == 1:
            self.pickups.append(Pickup("coin", 584, 540, 5))
        self.bg = self._build_background(rnd)

    # -- construcción ---------------------------------------------------------
    def _add_prop(self, cx, cy, sprite):
        r = cell_rect(cx, cy)
        self.pillars.append(r)
        self.props.append((r, sprite))

    def _build_layout(self, rnd):
        info = self.info
        singles = self.biome.d["singles"]
        if info["L"] == 1:                       # sala 1: la del diseño (tutorial)
            self._add_prop(4, 3, "prop_columna")
            self._add_prop(13, 3, "prop_columna")
            self.n_walls = 2
            return
        if info["boss"]:                         # sala del jefe: cuatro columnas flanqueando la alfombra
            for cx, cy in ((3, 2), (14, 2), (3, 7), (14, 7)):
                self._add_prop(cx, cy, "prop_columna" if info["biome"] == 2 else rnd.choice(singles))
            self.n_walls = 4
            return
        b, l = info["biome"], info["local"]
        cplx = l / 9 + 0.35 * b + (0.02 * info["depth"] if info["endless"] else 0)
        budget = round(4 + l * 1.5 + 2 * b) if not info["endless"] else min(30, 18 + info["depth"] // 3)
        big = any(k.rstrip("+") in ("golem", "knight", "beetle") for k in COMP[b][l - 1]) if not info["endless"] else True
        torches = ((127, 231), (871, 231))
        for piece in gen_walls(budget, cplx, rnd, halo=2 if big else 1):
            if any(r.inflate(70, 70).collidepoint(t) for r in piece["rects"] for t in torches):
                continue                       # no tapar las antorchas de las esquinas
            self.n_walls += 1
            if piece["name"] == "single":
                r = piece["rects"][0]
                self.pillars.append(r)
                self.props.append((r, rnd.choice(singles)))
            else:
                self.pillars += piece["rects"]
                self.slabs.append(piece["rects"])

    def _free(self, r, taken, margin=24):
        if not ARENA.inflate(-30, -30).contains(r):
            return False
        lane = pygame.Rect(GATE.x - 40, 170, GATE.w + 80, 150)
        if r.colliderect(lane) or r.inflate(60, 60).collidepoint(PLAYER_START):
            return False
        if any(r.inflate(50, 50).collidepoint(t) for t in ((127, 231), (871, 231))):      # antorchas
            return False
        if r.inflate(140, 100).collidepoint(PLAYER_START):
            return False
        if any(r.colliderect(w.inflate(margin, margin)) for w in self.pillars):
            return False
        return not any(r.colliderect(o.inflate(40, 40)) for o in taken)

    def _build_hazards(self, rnd):
        info = self.info
        spikes, traps, taken = [], [], []
        if info["L"] == 1:
            r = pygame.Rect(176, 480, 96, 28)
            return [r], []
        plan = hazard_plan(info)
        for _ in range(plan["spike"]):
            for _ in range(300):
                vertical = rnd.random() < 0.3
                w, h = (28, 96) if vertical else (96, 28)
                r = pygame.Rect(rnd.randint(ARENA.left, ARENA.right - w), rnd.randint(ARENA.top, ARENA.bottom - h), w, h)
                if self._free(r, taken):
                    spikes.append(r)
                    taken.append(r)
                    break
        for kind in ("veneno", "vent", "runa"):
            for _ in range(plan[kind]):
                w, h = Trap.SIZE[kind]
                for _ in range(300):
                    r = pygame.Rect(rnd.randint(ARENA.left, ARENA.right - w), rnd.randint(ARENA.top, ARENA.bottom - h), w, h)
                    if self._free(r, taken):
                        traps.append(Trap(kind, r, rnd.uniform(0, 4)))
                        taken.append(r)
                        break
        for _ in range(plan["sierra"]):
            for _ in range(300):
                length = rnd.randint(180, 320)
                if rnd.random() < 0.5:
                    x, y = rnd.randint(ARENA.left + 40, ARENA.right - length - 40), rnd.randint(ARENA.top + 40, ARENA.bottom - 40)
                    sweep, path = pygame.Rect(x - 24, y - 24, length + 48, 48), ((x, y), (x + length, y))
                else:
                    x, y = rnd.randint(ARENA.left + 40, ARENA.right - 40), rnd.randint(ARENA.top + 40, ARENA.bottom - length - 40)
                    sweep, path = pygame.Rect(x - 24, y - 24, 48, length + 48), ((x, y), (x, y + length))
                if self._free(sweep, taken, 30):
                    traps.append(Trap("sierra", pygame.Rect(x - 24, y - 24, 48, 48), rnd.uniform(0, 5), path))
                    taken.append(sweep)
                    break
        return spikes, traps

    def _blocked(self, rect):
        for r in self.pillars + [GATE] + self.spikes + [t.rect for t in self.traps]:
            if rect.colliderect(r.inflate(30, 30)):
                return True
        return False

    def _spawn_enemies(self, rnd):
        comp = compose_enemies(self.info, rnd)
        kinds = []
        for k, c in comp.items():
            kinds += [k] * c
        rnd.shuffle(kinds)
        area = ARENA.inflate(-90, -90)
        for key in kinds:
            kind, elite = key.rstrip("+"), key.endswith("+")
            if kind in BOSSES:
                e = Enemy(kind, ARENA.centerx, ARENA.top + 150, self.n, mode=self.mode)
                self.enemies.append(e)
                self.boss = e
                continue
            for _ in range(400):
                x, y = rnd.randint(area.left, area.right), rnd.randint(area.top, area.bottom)
                e = Enemy(kind, x, y, self.n, elite, self.mode)
                if elite and (self.info["boss"] or self.info["miniboss"]):
                    self.boss = e
                if self._blocked(e.rect) or math.hypot(x - PLAYER_START[0], y - PLAYER_START[1]) < 300:
                    continue
                if any(math.hypot(x - o.x, y - o.y) < 70 for o in self.enemies):
                    continue
                self.enemies.append(e)
                break
        self.total_enemies = len(self.enemies)

    def _build_background(self, rnd):
        a = self.assets
        bg = self.biome.compose(rnd).copy()

        def put(name, k, x, y):       # x, y en coordenadas de pantalla; (centro, base)
            img = a.get(name, k)
            bg.blit(img, img.get_rect(midbottom=(x - VX, y - VY)))
        key = self.biome.d["key"]
        for r in self.slabs:
            pass
        spots = []
        for _ in range(60):
            if len(spots) >= 3:
                break
            r = pygame.Rect(rnd.randint(ARENA.left + 20, ARENA.right - 70), rnd.randint(ARENA.top + 70, ARENA.bottom - 20), 48, 36)
            if not any(r.colliderect(w.inflate(10, 10)) for w in self.pillars) and not any(r.colliderect(s.inflate(16, 16)) for s in self.spikes) \
                    and not any(r.colliderect(t.rect.inflate(20, 20)) for t in self.traps) and not r.inflate(80, 80).collidepoint(PLAYER_START):
                spots.append(r)
        for i, r in enumerate(spots):         # decoración plana (no bloquea): huesos y setas
            name = "prop_huesos" if (key != "catacumbas" or i % 2 == 0) else "prop_setas"
            put(name, 3, r.centerx, r.bottom)
        if key == "cripta":                    # cadenas colgando del muro norte
            for bx in (400, 876):
                put("prop_cadena", 4, VX + bx * 0.75, 134 + 36 + 80 * 0.75 + 30)
        if key == "santuario":                 # estandartes del rey
            for bx in (340, 940):
                put("prop_estandarte", 4, VX + bx * 0.75, 134 + 36 + 88)
        return bg

    # -- ayudas ---------------------------------------------------------------
    def solids(self):
        s = list(self.pillars)
        if not self.cleared:
            s.append(GATE)
        return s

    def alive(self):
        return len(self.enemies)

    def _move(self, rect_center, w, h, dx, dy, solids, bounds=ARENA):
        """Mueve un cuerpo w×h por ejes separados con posiciones decimales (sin perder
        movimientos menores de 1 px). Devuelve el nuevo centro (x, y) como floats."""
        x, y = rect_center
        hw, hh = w / 2, h / 2

        def box(cx, cy):
            return pygame.Rect(round(cx - hw), round(cy - hh), w, h)

        x += dx
        for s in solids:
            if box(x, y).colliderect(s):
                x = s.left - hw if dx > 0 else s.right + hw if dx < 0 else x
        x = min(max(x, bounds.left + hw), bounds.right - hw)
        y += dy
        for s in solids:
            if box(x, y).colliderect(s):
                y = s.top - hh if dy > 0 else s.bottom + hh if dy < 0 else y
        y = min(max(y, bounds.top + hh), bounds.bottom - hh)
        return x, y

    def floating(self, s, x, y, color=C_CREAM):
        self.texts.append([s, x, y, color, 0.9])

    def burst(self, x, y, color, n=8, speed=140):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            v = random.uniform(speed * 0.4, speed)
            self.particles.append([x, y, math.cos(a) * v, math.sin(a) * v, random.uniform(0.25, 0.5), color])

    def explode(self, x, y, radius):
        """Explosión de una runa: daña al jugador si está dentro del radio."""
        for i in range(24):
            a = i / 24 * math.tau
            self.particles.append([x, y, math.cos(a) * 210, math.sin(a) * 210, 0.45, C_GOLD if i % 2 else C_RED])
        self.shake = max(self.shake, 0.18)
        self.sfx.play("kill")
        p = self.player
        if math.hypot(p.x - x, p.y - y) < radius + 12:
            self.hurt_player("runa")

    # -- daño al jugador ------------------------------------------------------
    def hurt_player(self, cause, hearts=1):
        p = self.player
        if p.invuln > 0 or self.dead:
            return
        p.hp -= hearts
        if hearts > 1:
            self.floating(f"-{hearts} ♥", p.x + 26, p.y - 46, C_RED)
        lost = min(HIT_PENALTY, p.score)          # los puntos nunca bajan de 0
        p.penalty += lost
        p.invuln = INVULN_TIME
        self.shake = 0.25
        self.cause = cause
        self.floating(f"-{HIT_PENALTY}", p.x, p.y - 30, C_RED)
        self.burst(p.x, p.y, C_RED, 10, 170)
        self.sfx.play("hurt")
        if p.hp <= 0:
            p.hp = 0
            self.dead = True
            self.sfx.play("lose")

    # -- bucle principal ------------------------------------------------------
    def update(self, dt, move, want_shoot):
        p = self.player
        self.t += dt
        p.time += dt
        p.anim += dt
        p.invuln = max(0.0, p.invuln - dt)
        p.cd = max(0.0, p.cd - dt)
        p.shoot_t = max(0.0, p.shoot_t - dt)
        self.shake = max(0.0, self.shake - dt)
        if self.cleared:
            self.door_anim = min(1.0, self.door_anim + dt * 2.5)

        mx, my = move
        p.moving = bool(mx or my)
        if p.moving:
            n = math.hypot(mx, my)
            dx, dy = mx / n * p.speed * dt, my / n * p.speed * dt
            p.x, p.y = self._move((p.x, p.y + 4), 22, 34, dx, dy, self.solids())
            p.y -= 4
            if mx:
                p.facing = 1 if mx > 0 else -1
        ax = p.aim_vec()[0]
        if abs(ax) > 0.3:
            p.facing = 1 if ax > 0 else -1

        if want_shoot and p.cd <= 0:
            self._player_shoot()

        active = self.t >= SPAWN_DELAY
        if active:
            for e in list(self.enemies):
                self._ai(e, dt)
            self._separate()
            for tr in self.traps:
                tr.update(dt, self)
        for e in self.enemies:
            e.flash = max(0.0, e.flash - dt)

        self._update_projectiles(dt)
        self._contacts()
        self._update_pickups(dt)

        if not self.enemies and not self.cleared and active:
            self.cleared = True
            p.room_pts += PTS_ROOM
            self.floating(f"+{PTS_ROOM}", ARENA.centerx, 300, C_GOLD)
            self.sfx.play("clear")
            self.sfx.play("door")
            p.rooms_done = max(p.rooms_done, self.n)

        for q in self.particles:
            q[0] += q[2] * dt
            q[1] += q[3] * dt
            q[4] -= dt
        self.particles = [q for q in self.particles if q[4] > 0]
        for tx in self.texts:
            tx[2] -= 38 * dt
            tx[4] -= dt
        self.texts = [tx for tx in self.texts if tx[4] > 0]

        if self.dead:
            return "dead"
        if self.cleared and p.rect.colliderect(DOOR_TRIGGER):
            return "door"
        return None

    def _player_shoot(self):
        p = self.player
        vx, vy = p.aim_vec()
        base = math.atan2(vy, vx)
        for off in MULTI_ANGLES[p.multi]:
            a = base + math.radians(off)
            sx, sy = p.x + vx * 22, p.y + vy * 22 - 2
            self.projectiles.append(Projectile(sx, sy, math.cos(a) * 560, math.sin(a) * 560, "player", p.damage))
        p.cd = 1.0 / p.rate
        p.shoot_t = 0.14
        self.sfx.play("shoot")

    # -- movimiento de enemigos -----------------------------------------------
    def _waypoint(self, e, tx, ty):
        """Punto al que ir: el objetivo si se ve, o la esquina de muro más corta para rodearlo."""
        def clear(ax, ay, bx, by):      # el cuerpo del enemigo tiene tamaño: se infla el muro
            return not any(pl.inflate(e.w, e.h).clipline((ax, ay), (bx, by)) for pl in self.pillars)
        if clear(e.x, e.y, tx, ty):
            return tx, ty
        best, bd = None, 1e9
        off = max(26, e.w // 2 + 8)
        for pl in self.pillars:
            for cx, cy in ((pl.left - off, pl.top - off), (pl.right + off, pl.top - off),
                           (pl.left - off, pl.bottom + off), (pl.right + off, pl.bottom + off)):
                if not ARENA.collidepoint(cx, cy) or math.hypot(cx - e.x, cy - e.y) < 24 \
                        or not clear(e.x, e.y, cx, cy):
                    continue                  # fuera de la sala, ya alcanzada o tapada
                d = math.hypot(cx - e.x, cy - e.y) + math.hypot(tx - cx, ty - cy)
                if d < bd:
                    best, bd = (cx, cy), d
        return best or (tx, ty)

    def _steer(self, e, ux, uy, speed, dt):
        """Avanza hacia (ux, uy) esquivando muros: prueba ángulos alternativos."""
        for off in (0, 40, -40, 80, -80, 120, -120):
            a = math.atan2(uy, ux) + math.radians(off * e.side)
            dx, dy = math.cos(a) * speed * dt, math.sin(a) * speed * dt
            nx, ny = self._move((e.x, e.y), e.w, e.h, dx, dy, self.solids())
            if abs(nx - e.x) + abs(ny - e.y) > 0.2 * speed * dt:
                e.x, e.y = nx, ny
                return True
        e.side *= -1
        return False

    def _unjam(self, e, dt, wants):
        """Red de seguridad: si quiere avanzar y lleva 1,5 s sin moverse, se desatasca."""
        if e.unstick > 0:
            e.unstick -= dt
            self._steer(e, e.ud[0], e.ud[1], max(e.speed, 40) * 1.3, dt)
            return True
        e.ref_t += dt
        if e.ref_t >= 1.5:
            if wants and math.hypot(e.x - e.ref[0], e.y - e.ref[1]) < 10:
                a = random.uniform(0, math.tau)
                e.ud, e.unstick = (math.cos(a), math.sin(a)), 0.7
            e.ref, e.ref_t = (e.x, e.y), 0.0
        return False

    def _chase(self, e, dt, d, speed=None, wiggle=0.0):
        if d > 60 and self._unjam(e, dt, True):
            return
        p = self.player
        wx, wy = self._waypoint(e, p.x, p.y)
        vx, vy = wx - e.x, wy - e.y
        vd = math.hypot(vx, vy) or 1
        vx, vy = vx / vd, vy / vd
        if wiggle and (wx, wy) == (p.x, p.y):
            w = math.sin(e.anim * 5 + e.phase) * wiggle
            vx, vy = vx - vy * w, vy + vx * w
            n = math.hypot(vx, vy) or 1
            vx, vy = vx / n, vy / n
        self._steer(e, vx, vy, e.speed if speed is None else speed, dt)

    def _fire(self, e, kind, speed, offsets=(0,), **kw):
        base = math.atan2(e.aim[1], e.aim[0])
        for off in offsets:
            a = base + math.radians(off)
            pr = Projectile(e.x, e.y, math.cos(a) * speed, math.sin(a) * speed, kind, **kw)
            pr.heavy = e.kind in BOSSES or e.elite
            self.projectiles.append(pr)

    def _ring(self, e, kind, speed, n, offset=0.0):
        for i in range(n):
            a = offset + i * math.tau / n
            pr = Projectile(e.x, e.y, math.cos(a) * speed, math.sin(a) * speed, kind)
            pr.heavy = e.kind in BOSSES or e.elite
            self.projectiles.append(pr)

    # -- IA -------------------------------------------------------------------
    def _ai(self, e, dt):
        p = self.player
        e.anim += dt
        dx, dy = p.x - e.x, p.y - e.y
        d = math.hypot(dx, dy) or 1.0
        getattr(self, "_ai_" + e.kind)(e, dt, d, dx / d, dy / d)

    def _ai_slime(self, e, dt, d, ux, uy):
        self._chase(e, dt, d)

    def _ai_bat(self, e, dt, d, ux, uy):
        self._chase(e, dt, d, wiggle=0.9)

    def _ai_rat(self, e, dt, d, ux, uy):
        self._chase(e, dt, d, wiggle=0.4)

    def _ranged(self, e, dt, d, ux, uy, ideal, wind, fire, need_los=True):
        """Tirador: mantiene la distancia, se detiene, apunta y dispara si hay línea de tiro."""
        p = self.player
        los = (not need_los) or not any(pl.inflate(18, 18).clipline((e.x, e.y), (p.x, p.y)) for pl in self.pillars)
        if e.state == "move":
            e.cd -= dt
            moving = d > ideal + 40 or not los
            if self._unjam(e, dt, moving):
                return
            if moving:
                self._chase(e, dt, d)
            elif d < ideal - 90:
                self._steer(e, -ux, -uy, e.speed * 0.8, dt)
            if e.cd <= 0 and d < 560 and los:
                e.state, e.st, e.aim = "wind", wind, (ux, uy)
        else:
            e.st -= dt
            if e.st > 0.2:
                e.aim = (ux, uy)             # apunta hasta el último instante
            if e.st <= 0:
                fire(e)
                e.state, e.cd = "move", e.base_cd

    def _ai_skeleton(self, e, dt, d, ux, uy):
        self._ranged(e, dt, d, ux, uy, 230, 0.55, lambda e: self._fire(e, "arrow", 290))

    def _ai_archer(self, e, dt, d, ux, uy):       # bolas moradas que atraviesan los muros: dispara sin verte
        self._ranged(e, dt, d, ux, uy, 260, 0.5, lambda e: self._fire(e, "phantom", 230), need_los=False)

    def _ai_acolyte(self, e, dt, d, ux, uy):
        fan = (-18, 0, 18) if self.n >= 7 else (0,)
        self._ranged(e, dt, d, ux, uy, 280, 0.65, lambda e: self._fire(e, "orb", 200, fan))

    def _ai_ghost(self, e, dt, d, ux, uy):       # orbe teledirigido: gira hacia ti, pero los muros lo detienen
        self._ranged(e, dt, d, ux, uy, 250, 0.6,
                     lambda e: self._fire(e, "homing", 125, (0,), life=6.0, turn=1.5))

    def _ai_mushroom(self, e, dt, d, ux, uy):    # torreta inmóvil: ráfaga de esporas en círculo
        if e.state == "move":
            e.cd -= dt
            if e.cd <= 0 and d < 650:
                e.state, e.st = "wind", 0.5
        else:
            e.st -= dt
            if e.st <= 0:
                self._ring(e, "spore", 115, 8, random.uniform(0, math.tau))
                e.state, e.cd = "move", e.base_cd

    def _ai_serpent(self, e, dt, d, ux, uy):
        if e.state == "move":
            e.cd -= dt
            self._chase(e, dt, d, wiggle=0.7)
            if e.cd <= 0 and d < 460:
                e.state, e.st, e.aim = "wind", 0.4, (ux, uy)
        else:
            e.st -= dt
            if e.st > 0.15:
                e.aim = (ux, uy)
            if e.st <= 0:
                self._fire(e, "orb", 240, (-9, 9))
                e.state, e.cd = "move", e.base_cd

    def _dash(self, e, dt, speed):
        """Avanza en línea recta por e.dirv; devuelve False si choca contra un muro."""
        dx, dy = e.dirv[0] * speed * dt, e.dirv[1] * speed * dt
        nx, ny = self._move((e.x, e.y), e.w, e.h, dx, dy, self.solids())
        moved = math.hypot(nx - e.x, ny - e.y)
        e.x, e.y = nx, ny
        return moved > 0.4 * math.hypot(dx, dy)

    def _ai_spider(self, e, dt, d, ux, uy):      # se acerca a trompicones y salta sobre ti
        if e.state == "move":
            e.cd -= dt
            self._chase(e, dt, d, speed=e.speed * 0.8, wiggle=0.8)
            if e.cd <= 0 and d < 420:
                e.state, e.st, e.aim = "wind", 0.45, (ux, uy)
        elif e.state == "wind":
            e.st -= dt
            if e.st > 0.15:
                e.aim = (ux, uy)
            if e.st <= 0:
                e.state, e.st, e.dirv = "lunge", 0.35, e.aim
        else:
            e.st -= dt
            if not self._dash(e, dt, 390) or e.st <= 0:
                e.state, e.cd = "move", e.base_cd

    def _ai_knight(self, e, dt, d, ux, uy):      # camina con normalidad y lanza un abanico corto de 5 bolas de fuego
        if e.state == "move":
            e.cd -= dt
            self._chase(e, dt, d)
            if e.cd <= 0 and d < 250:
                e.state, e.st, e.aim = "wind", 0.55, (ux, uy)
        else:
            e.st -= dt
            if e.st > 0.2:
                e.aim = (ux, uy)
            if e.st <= 0:
                self._fire(e, "orb", 210, (-40, -20, 0, 20, 40), life=0.7)       # corto alcance (~150 px)
                e.state, e.cd = "move", e.base_cd

    def _ai_golem(self, e, dt, d, ux, uy):       # lento y resistente: pisotón con onda de rocas
        if e.state == "move":
            e.cd -= dt
            self._chase(e, dt, d)
            if e.cd <= 0 and d < 420:
                e.state, e.st = "wind", 0.8
        elif e.state == "wind":
            e.st -= dt
            if e.st <= 0:
                self._ring(e, "rock", 150, 10, random.uniform(0, math.tau))
                self.shake = max(self.shake, 0.15)
                e.state, e.st = "rest", 0.5
        else:
            e.st -= dt
            if e.st <= 0:
                e.state, e.cd = "move", e.base_cd

    def _ai_mimic(self, e, dt, d, ux, uy):       # cofre que despierta al acercarte o al ser herido
        if e.state == "dormant":
            e.cd -= dt
            if d < 170 or e.cd <= 0 or e.hp < e.maxhp:
                e.state, e.st = "reveal", 0.5
                self.sfx.play("hit")
            return
        if e.state == "reveal":
            e.st -= dt
            if e.st <= 0:
                e.state = "move"
            return
        self._chase(e, dt, d)

    def _boss_phase(self, e, dt):
        """Fase del jefe (0 reposo, 1 ataque, 2 furia) según su vida; cambia de sprite e invoca esbirros."""
        frac = e.hp / e.maxhp
        ph = 0 if frac > 0.66 else 1 if frac > 0.33 else 2
        if ph != e.phase_i:
            e.phase_i = ph
            self.floating(("", "¡ATAQUE!", "¡FURIA!")[ph], e.x, e.y - 90, C_RED)
            self.shake = 0.3
            self._summon(e)
        e.sprite = BOSS_SPR[e.kind][ph]
        e.cd2 -= dt
        if e.cd2 <= 0:
            e.cd2 = BOSS_SUMMON_EVERY[e.kind]
            self._summon(e, True)
        return ph

    def _ai_boss(self, e, dt, d, ux, uy):          # Rey del umbral: orbes en abanico y en anillo
        ph = self._boss_phase(e, dt)
        speed = (40, 55, 72)[ph] * (e.speed / ENEMY["boss"]["speed"])
        fm = e.fm
        if e.state == "move":
            e.cd -= dt
            if d > 270:
                self._chase(e, dt, d, speed=speed)
            elif d < 180:
                self._steer(e, -ux, -uy, speed, dt)
            if e.cd <= 0:
                e.state, e.st, e.aim = "wind", 0.6, (ux, uy)
        else:
            e.st -= dt
            if e.st > 0.2:
                e.aim = (ux, uy)
            if e.st <= 0:
                if ph == 0:
                    self._fire(e, "orb", 190, (-14, 0, 14))
                elif ph == 1:
                    self._fire(e, "orb", 210, (-28, -14, 0, 14, 28))
                else:
                    self._ring(e, "orb", 150, 12, random.uniform(0, math.tau))
                    self._fire(e, "orb", 230, (-10, 0, 10))
                e.state, e.cd = "move", (2.2, 1.7, 1.3)[ph] / fm

    def _ai_sepulturero(self, e, dt, d, ux, uy):   # martillazo con onda de rocas y embestida
        ph = self._boss_phase(e, dt)
        sp = (40, 52, 66)[ph] * e.speed / ENEMY["sepulturero"]["speed"]
        if e.state == "move":
            e.cd -= dt
            self._chase(e, dt, d, speed=sp)
            if e.cd <= 0:                              # la embestida es el ataque más frecuente
                if ph == 0:
                    e.atk, e.alt = ("charge" if e.alt else "slam"), not e.alt
                elif ph == 1:
                    e.atk = "slam" if e.bursts % 3 == 0 else "charge"
                    e.bursts += 1
                else:
                    e.atk = "slam" if e.bursts % 4 == 0 else "charge"
                    e.bursts += 1
                e.state, e.st, e.aim = "wind", (0.8 if e.atk == "slam" else 0.5), (ux, uy)
        elif e.state == "wind":
            e.st -= dt
            if e.atk == "charge" and e.st > 0.2:
                e.aim = (ux, uy)
            if e.st <= 0:
                if e.atk == "slam":
                    self._ring(e, "rock", 150, (10, 12, 14)[ph], random.uniform(0, math.tau))
                    self.shake = max(self.shake, 0.3)
                    e.state, e.st = "rest", 0.55
                else:
                    e.state, e.st, e.dirv = "dash", 0.6, e.aim
        elif e.state == "dash":
            e.st -= dt
            if not self._dash(e, dt, (320, 360, 400)[ph]) or e.st <= 0:
                e.state, e.st = "rest", 0.5
        else:
            e.st -= dt
            if e.st <= 0:
                e.state, e.cd = "move", (2.0, 1.5, 1.0)[ph] / e.fm

    def _ai_matriarca(self, e, dt, d, ux, uy):     # esporas en anillo, abanico y espiral
        ph = self._boss_phase(e, dt)
        sp = (34, 40, 50)[ph] * e.speed / ENEMY["matriarca"]["speed"]
        if e.state == "move":
            e.cd -= dt
            if d > 240:
                self._chase(e, dt, d, speed=sp)
            elif d < 150:
                self._steer(e, -ux, -uy, sp, dt)
            if e.cd <= 0:
                e.state, e.st, e.aim = "wind", 0.6, (ux, uy)
        elif e.state == "wind":
            e.st -= dt
            if e.st > 0.2:
                e.aim = (ux, uy)
            if e.st <= 0:
                if ph == 0:
                    self._ring(e, "spore", 105, 8, random.uniform(0, math.tau))
                elif ph == 1:
                    self._fire(e, "spore", 135, (-30, -15, 0, 15, 30))
                    self._ring(e, "spore", 95, 8, random.uniform(0, math.tau))
                if ph < 2:
                    e.state, e.cd = "move", (2.8, 2.2)[ph] / e.fm
                else:
                    e.state, e.bursts, e.st = "burst", 4, 0.0
        else:                                       # furia: espiral de anillos de esporas
            e.st -= dt
            if e.st <= 0:
                self._ring(e, "spore", 120, 8, e.bursts * 0.4)
                e.bursts -= 1
                e.st = 0.3
            if e.bursts <= 0:
                e.state, e.cd = "move", 2.0 / e.fm

    # -- Bestiario II ---------------------------------------------------------
    def _ai_hand(self, e, dt, d, ux, uy):
        """Viaja bajo tierra (invisible e inmune), avisa con un círculo y emerge bajo tus pies; luego queda expuesta."""
        e.st -= dt
        if e.state == "move":                       # bajo tierra
            self._chase(e, dt, d, speed=e.speed * 0.8)
            if random.random() < 0.25:
                self.particles.append([e.x, e.y + 8, random.uniform(-25, 25), random.uniform(-25, 0), 0.3, (118, 100, 84)])
            if e.st <= 0:
                if d < 440:
                    e.state, e.st, e.dirv = "wind", 0.8, (self.player.x, self.player.y)
                else:
                    e.st = 0.5
        elif e.state == "wind":                     # marca el punto donde va a emerger
            if e.st <= 0:
                tx, ty = e.dirv
                probe = pygame.Rect(0, 0, e.w, e.h)
                probe.center = (tx, ty)
                if ARENA.inflate(-30, -30).contains(probe) and not any(probe.colliderect(w) for w in self.pillars):
                    e.x, e.y = tx, ty
                for i in range(14):
                    a = i / 14 * math.tau
                    self.particles.append([e.x, e.y, math.cos(a) * 150, math.sin(a) * 150, 0.3, (140, 118, 96)])
                if math.hypot(self.player.x - e.x, self.player.y - e.y) < 46:
                    self.hurt_player("contact")
                self.shake = max(self.shake, 0.05)
                e.state, e.st = "up", 2.4
        elif e.st <= 0:                              # emergida (vulnerable) hasta que vuelve a enterrarse
            e.state, e.st = "move", random.uniform(1.0, 1.8)

    def _ai_mosquito(self, e, dt, d, ux, uy):     # vuelo errático: cambia de rumbo a cada instante
        e.st -= dt
        if e.st <= 0:
            e.st = random.uniform(0.25, 0.6)
            a = random.uniform(0, math.tau)
            e.ud = (math.cos(a), math.sin(a))
        p = self.player
        wx, wy = self._waypoint(e, p.x, p.y)
        vx, vy = wx - e.x, wy - e.y
        vd = math.hypot(vx, vy) or 1
        vx, vy = vx / vd * 0.8 + e.ud[0] * 0.9, vy / vd * 0.8 + e.ud[1] * 0.9
        n = math.hypot(vx, vy) or 1
        self._steer(e, vx / n, vy / n, e.speed, dt)

    def _ai_larva(self, e, dt, d, ux, uy):
        self._chase(e, dt, d, wiggle=0.5)

    def _ai_vine(self, e, dt, d, ux, uy):         # inmóvil: muerde de cerca; de lejos, 7 bolas una a una cada 0,5 s
        if e.state == "move":
            e.cd -= dt
            if d < 105 and e.cd <= 0:
                e.state, e.st = "wind", 0.25
            elif e.cd <= 0 and d < 480:
                e.state, e.bursts, e.st = "burst", 7, 0.0
        elif e.state == "wind":                     # mordisco
            e.st -= dt
            if e.st <= 0:
                for i in range(14):
                    a = i / 14 * math.tau
                    self.particles.append([e.x, e.y, math.cos(a) * 160, math.sin(a) * 160, 0.3, C_RED])
                if math.hypot(self.player.x - e.x, self.player.y - e.y) < 88:
                    self.hurt_player("contact")
                e.state, e.cd = "move", 0.7
        else:                                       # ráfaga: cada bola apunta al jugador en el momento de salir
            e.st -= dt
            if e.st <= 0:
                e.aim = (ux, uy)
                self._fire(e, "spore", 150)
                e.bursts -= 1
                e.st = 0.5
                if e.bursts <= 0:
                    e.state, e.cd = "move", 2.0 / e.fm

    def _roll(self, e, dt, speed):
        """Rueda en línea recta y rebota contra muros y pilares."""
        dx, dy = e.dirv[0] * speed * dt, e.dirv[1] * speed * dt
        solids = self.solids()
        nx, _ = self._move((e.x, e.y), e.w, e.h, dx, 0, solids)
        bounced = False
        if abs(nx - e.x) < 0.4 * abs(dx):
            e.dirv, bounced = (-e.dirv[0], e.dirv[1]), True
        else:
            e.x = nx
        _, ny = self._move((e.x, e.y), e.w, e.h, 0, dy, solids)
        if abs(ny - e.y) < 0.4 * abs(dy):
            e.dirv, bounced = (e.dirv[0], -e.dirv[1]), True
        else:
            e.y = ny
        if bounced:                                  # rebote con un pequeño desvío al azar
            a = math.atan2(e.dirv[1], e.dirv[0]) + random.uniform(-0.25, 0.25)
            e.dirv = (math.cos(a), math.sin(a))
            self.burst(e.x, e.y, C_STONE, 4, 90)

    def _ai_beetle(self, e, dt, d, ux, uy):       # camina blindado; se enrolla y rebota por la sala; luego queda mareado
        if e.state == "move":
            e.cd -= dt
            self._chase(e, dt, d, speed=e.speed * 0.8)
            if e.cd <= 0 and d < 450:
                e.state, e.st, e.aim, e.dirv = "wind", 0.7, (ux, uy), (ux, uy)
        elif e.state == "wind":
            e.st -= dt
            if e.st <= 0:
                e.state, e.st = "roll", 2.6
        elif e.state == "roll":
            e.st -= dt
            self._roll(e, dt, 235)
            if e.st <= 0:
                e.state, e.st = "rest", 1.6
        else:
            e.st -= dt
            if e.st <= 0:
                e.state, e.cd = "move", e.base_cd

    def _ai_gargoyle(self, e, dt, d, ux, uy):     # lenta: 5 s avanza y 5 s es piedra (inmune e inmóvil)
        e.st -= dt
        if e.state == "move":
            self._chase(e, dt, d, wiggle=0.3)
        if e.st <= 0:
            e.state = "stone" if e.state == "move" else "move"
            e.st = 5.0
            self.burst(e.x, e.y, C_STONE, 8, 90)

    def _ai_toad(self, e, dt, d, ux, uy):         # salta sobre ti y al caer lanza un yoyó que vuelve a su mano
        if e.state == "move":
            e.cd -= dt
            self._chase(e, dt, d, speed=e.speed * 0.5)
            if e.cd <= 0 and d < 400:
                e.state, e.st, e.aim = "wind", 0.5, (ux, uy)
        elif e.state == "wind":
            e.st -= dt
            if e.st > 0.15:
                e.aim = (ux, uy)
            if e.st <= 0:
                e.state, e.st, e.dirv = "leap", 0.5, e.aim
        elif e.state == "leap":
            e.st -= dt
            if not self._dash(e, dt, 290) or e.st <= 0:
                e.aim = (ux, uy)
                self._fire(e, "yoyo", 210, (0,), owner=e)
                e.state, e.st = "rest", 1.5
        else:
            e.st -= dt
            if e.st <= 0:
                e.state, e.cd = "move", e.base_cd

    def _summon(self, e, periodic_only=False):
        """Invoca esbirros según BOSS_SUMMON (respetando el máximo de cada tipo vivo)."""
        for kind, n, cap, periodic in BOSS_SUMMON.get(e.kind, ()):
            if periodic_only and not periodic:
                continue
            alive = sum(1 for m in self.enemies if m.kind == kind)
            for _ in range(n):
                if alive >= cap:
                    break
                for _ in range(60):
                    x, y = e.x + random.randint(-170, 170), e.y + random.randint(-100, 170)
                    m = Enemy(kind, x, y, self.n, mode=self.mode)
                    if ARENA.inflate(-60, -60).contains(m.rect) and not self._blocked(m.rect) \
                            and math.hypot(x - self.player.x, y - self.player.y) > 160:
                        self.enemies.append(m)
                        self.burst(x, y, C_PURPLE, 10, 120)
                        alive += 1
                        break

    def _separate(self):
        es = self.enemies
        solids = self.solids()
        for i in range(len(es)):
            for j in range(i + 1, len(es)):
                a, b = es[i], es[j]
                if a.kind in ("mushroom", "vine") or b.kind in ("mushroom", "vine"):
                    continue
                dx, dy = b.x - a.x, b.y - a.y
                d = math.hypot(dx, dy)
                lim = (a.w + b.w) / 2 * 0.8
                if 0 < d < lim:
                    push = (lim - d) / 2
                    ux, uy = dx / d, dy / d
                    a.x, a.y = self._move((a.x, a.y), a.w, a.h, -ux * push, -uy * push, solids)
                    b.x, b.y = self._move((b.x, b.y), b.w, b.h, ux * push, uy * push, solids)
        for e in es:
            self._push_out(e)

    def _push_out(self, e):
        """Si un enemigo acabara dentro de un muro, lo saca por el lado más cercano."""
        for s in self.solids():
            r = e.rect
            if r.colliderect(s):
                o, dx, dy = min(((r.right - s.left, -1, 0), (s.right - r.left, 1, 0),
                                 (r.bottom - s.top, 0, -1), (s.bottom - r.top, 0, 1)), key=lambda t: t[0])
                e.x += dx * o
                e.y += dy * o
        e.x = min(max(e.x, ARENA.left + e.w / 2), ARENA.right - e.w / 2)      # decimales: sin truncar
        e.y = min(max(e.y, ARENA.top + e.h / 2), ARENA.bottom - e.h / 2)

    # -- proyectiles, contactos y objetos ------------------------------------
    def _update_projectiles(self, dt):
        p = self.player
        keep = []
        solids = self.solids()
        for pr in self.projectiles:
            pr.age += dt
            if pr.kind == "yoyo":                 # sale, llega a su alcance y vuelve a la mano de quien lo lanzó
                o = pr.owner
                if o is not None and o in self.enemies:
                    pr.home = (o.x, o.y)
                if pr.phase == "out" and pr.age >= 0.75:
                    pr.phase = "back"
                if pr.phase == "back":
                    hx, hy = pr.home
                    if math.hypot(hx - pr.x, hy - pr.y) < 14:
                        continue
                    ang = math.atan2(hy - pr.y, hx - pr.x)
                    pr.vx, pr.vy = math.cos(ang) * 230, math.sin(ang) * 230
            if pr.turn:                       # orbe teledirigido: gira hacia el jugador
                ang = math.atan2(pr.vy, pr.vx)
                want = math.atan2(p.y - pr.y, p.x - pr.x)
                diff = (want - ang + math.pi) % math.tau - math.pi
                ang += max(-pr.turn * dt, min(pr.turn * dt, diff))
                sp = math.hypot(pr.vx, pr.vy)
                pr.vx, pr.vy = math.cos(ang) * sp, math.sin(ang) * sp
            pr.x += pr.vx * dt
            pr.y += pr.vy * dt
            if pr.life is not None:
                pr.life -= dt
                if pr.life <= 0:
                    continue
            if pr.kind in ("orb", "homing", "phantom"):
                pr.trail.append((pr.x, pr.y))
                pr.trail = pr.trail[-5:]
            r = pr.rect
            # los muros (pilares, paredes, reja) bloquean los disparos
            if not ARENA.contains(r) or (pr.kind != "phantom" and any(r.colliderect(s) for s in solids)):
                self.burst(pr.x, pr.y, C_STONE if pr.kind == "player" else C_RED, 4, 80)
                if pr.kind == "yoyo" and pr.phase == "out":      # al chocar, el yoyó rebota y vuelve
                    pr.phase = "back"
                    keep.append(pr)
                continue
            if pr.kind == "player":
                hit = None
                for e in self.enemies:
                    if not e.untargetable and r.colliderect(e.rect):
                        hit = e
                        break
                if hit and hit.kind == "gargoyle" and hit.state == "stone":      # convertida en piedra: inmune
                    self.burst(pr.x, pr.y, C_STONE, 6, 100)
                    self.sfx.play("hit")
                    continue
                if hit:
                    dmg = pr.damage
                    if hit.kind == "beetle" and hit.state != "rest":              # caparazón
                        dmg = 0.0 if hit.state == "roll" else dmg * 0.5           # rodando es inmune
                        self.burst(pr.x, pr.y, C_STONE, 5, 120)
                        if dmg == 0:
                            continue
                    hit.hp -= dmg
                    hit.flash = 0.08
                    self.burst(pr.x, pr.y, C_CREAM, 4, 110)
                    if hit.hp <= 0:
                        self._kill(hit)
                    else:
                        self.sfx.play("hit")
                    continue
            else:
                if r.colliderect(p.rect):
                    if p.invuln <= 0:
                        self.hurt_player("projectile", 2 if pr.heavy else 1)
                    if pr.kind != "yoyo":             # el yoyó sigue su camino aunque te alcance
                        continue
            keep.append(pr)
        self.projectiles = keep

    def _kill(self, e):
        p = self.player
        if e in self.enemies:
            self.enemies.remove(e)
        p.kills += 1
        boss_like = e.kind in BOSSES or e is self.boss
        mult = 5 if boss_like else 2 if e.elite else 1
        p.enemy_pts += PTS_KILL * mult
        self.floating(f"+{PTS_KILL * mult}", e.x, e.y - 20, C_CREAM)
        self.burst(e.x, e.y, C_CREAM, 12 if mult == 1 else 30, 190)
        self.sfx.play("kill")
        if e.kind == "larva" and not self.cleared:      # la larva revienta y suelta esporas
            self._ring(e, "spore", 85, 6, random.uniform(0, math.tau))
        if boss_like:                         # el jefe cae: lluvia de monedas (sus esbirros siguen vivos)
            self.shake = 0.5
            for _ in range(10):
                self.pickups.append(Pickup("coin", e.x + random.randint(-70, 70), e.y + random.randint(-50, 60), 10))
            self.projectiles = [x for x in self.projectiles if x.kind == "player"]
            if self.enemies:                      # los esbirros siguen vivos: hay que acabar con ellos
                self.floating("¡Acaba con los esbirros!", ARENA.centerx, 300, C_GOLD)
            return
        n = 3 if e.elite else 1
        for _ in range(n):
            self.pickups.append(Pickup("coin", e.x + random.randint(-16, 16), e.y + random.randint(-12, 12), e.coin))
        if random.random() < 0.35:
            self.pickups.append(Pickup("coin", e.x + random.randint(-18, 18), e.y + random.randint(-14, 14), 1))
        if random.random() < (0.5 if e.elite else 0.12):
            self.pickups.append(Pickup("potion", e.x + random.randint(-22, 22), e.y + 10))

    def _contacts(self):
        p = self.player
        if p.invuln > 0 or self.dead:
            return
        pr = p.rect
        for s in self.spikes:
            if pr.colliderect(s.inflate(-10, -10)):
                self.hurt_player("spikes")
                return
        for tr in self.traps:
            if tr.hits(pr):
                self.hurt_player(Trap.CAUSE[tr.kind])
                return
        if self.t >= SPAWN_DELAY:
            for e in self.enemies:
                if e.harmless:
                    continue
                if pr.colliderect(e.rect.inflate(-6, -6)):
                    self.hurt_player("contact")
                    return

    def _update_pickups(self, dt):
        p = self.player
        keep = []
        for it in self.pickups:
            it.t += dt
            it.spawn = max(0.0, it.spawn - dt)
            if self.cleared and (it.kind == "coin" or p.hp < p.max_hp):   # imán al limpiar la sala
                dx, dy = p.x - it.x, p.y - it.y
                d = math.hypot(dx, dy) or 1
                it.x += dx / d * 460 * dt
                it.y += dy / d * 460 * dt
            if it.spawn <= 0 and p.rect.inflate(14, 14).colliderect(it.rect):
                p.items += 1
                p.item_pts += PTS_ITEM
                if it.kind == "coin":
                    p.coins += it.value
                    self.coins_collected += it.value
                    self.floating(f"+{it.value}", it.x, it.y - 16, C_GOLD)
                    self.sfx.play("coin")
                else:
                    p.hp = min(p.max_hp, p.hp + 1)
                    self.floating("+1 ♥", it.x, it.y - 16, C_RED)
                    self.sfx.play("potion")
                continue
            keep.append(it)
        self.pickups = keep

    # -- dibujo ---------------------------------------------------------------
    def draw(self, surf, t_global):
        a = self.assets
        p = self.player
        ox = oy = 0
        if self.shake > 0:
            ox, oy = random.randint(-4, 4), random.randint(-3, 3)
        view = self.bg.copy()
        for s, sp in zip(self.spikes, self.spike_imgs):
            view.blit(sp, (s.x - VX, s.y - VY))
        self._draw_traps_floor(view)
        for x, y in ((111, 97), (855, 97)):
            self.ui.draw_torch(view, a, x, y, t_global)
        drawables = []
        for rects in self.slabs:
            drawables.append((max(r.bottom for r in rects), "slab", rects))
        for rect, spr in self.props:
            drawables.append((rect.bottom, "prop", (rect, spr)))
        for it in self.pickups:
            drawables.append((it.y, "pickup", it))
        for e in self.enemies:
            drawables.append((e.y + e.h / 2, "enemy", e))
        drawables.append((p.y + 24, "player", p))
        drawables.sort(key=lambda d: d[0])
        self._draw_gate(view)
        for e in self.enemies:                # telegrafía de los ataques
            if e.state in ("wind",) and int(e.st * 14) % 2 == 0 and e.kind not in ("mushroom", "golem", "matriarca", "hand") \
                    and not (e.kind == "sepulturero" and e.atk == "slam") and not (e.kind == "vine" and e.atk == "bite"):
                col = C_RED if e.kind in ("skeleton", "knight", "boss", "sepulturero", "beetle") else (240, 150, 70)
                if e.kind == "archer":
                    col = (190, 130, 255)
                ex, ey = e.x - VX, e.y - VY
                pygame.draw.line(view, col, (ex, ey), (ex + e.aim[0] * 170, ey + e.aim[1] * 170), 2)
        vx, vy = p.aim_vec()
        px, py = p.x - VX, p.y - VY
        sx, sy, ex, ey = px + vx * 34, py + vy * 34, px + vx * 64, py + vy * 64
        pygame.draw.line(view, C_PURPLE_L, (sx, sy), (ex, ey), 2)
        ang = math.atan2(vy, vx)
        pygame.draw.polygon(view, C_PURPLE_L, [(ex + math.cos(ang) * 6, ey + math.sin(ang) * 6),
                                               (ex + math.cos(ang + 2.6) * 7, ey + math.sin(ang + 2.6) * 7),
                                               (ex + math.cos(ang - 2.6) * 7, ey + math.sin(ang - 2.6) * 7)])
        for _, kind, obj in drawables:
            if kind == "slab":
                for r in obj:
                    self.ui.draw_block(view, r.move(-VX, -VY), self.biome)
            elif kind == "prop":
                rect, spr = obj
                img = a.get(spr, 4)
                view.blit(a.shadow, a.shadow.get_rect(center=(rect.centerx - VX, rect.bottom - VY - 2)))
                view.blit(img, img.get_rect(midbottom=(rect.centerx - VX, rect.bottom - VY + 4)))
            elif kind == "pickup":
                self._draw_pickup(view, obj)
            elif kind == "enemy":
                self._draw_enemy(view, obj)
            else:
                self._draw_player(view)
        for pr in self.projectiles:
            self._draw_projectile(view, pr)
        for q in self.particles:
            pygame.draw.rect(view, q[5], (q[0] - VX - 2, q[1] - VY - 2, 4, 4))
        for s, x, y, col, life in self.texts:
            img = self.ui.font("mono", 16, True).render(s, True, col)
            img.set_alpha(int(255 * min(1, life / 0.4)))
            view.blit(img, img.get_rect(center=(x - VX, y - VY)))
        if self.boss and self.boss in self.enemies:
            self._draw_boss_bar(view)
        if self.t < 1.6:
            al = int(255 * min(1, (1.6 - self.t) / 0.6))
            self.ui.text(view, self.info["name"].upper() if self.info["boss"] else f"NIVEL {self.n}", "pix", 24, C_CREAM,
                 (VIEW_W // 2, 270), "center", alpha=al)
            self.ui.text(view, "¡Prepárate!" if not self.info["boss"] else "¡El jefe te espera!", "ui", 18, C_PURPLE_L,
                 (VIEW_W // 2, 308), "center", True, alpha=al)
        surf.blit(view, (VX + ox, VY + oy))

    def _draw_boss_bar(self, v):
        b = self.boss
        w = 420
        x, y = VIEW_W // 2 - w // 2, 74
        pygame.draw.rect(v, C_DEEP, (x - 3, y - 3, w + 6, 16))
        pygame.draw.rect(v, (90, 40, 50), (x, y, w, 10))
        pygame.draw.rect(v, C_RED, (x, y, int(w * max(0, b.hp) / b.maxhp), 10))
        name = BOSS_NAME.get(b.kind) or "GIGANTE: " + KIND_NAME.get(b.kind, b.kind.upper())
        self.ui.text(v, name, "mono", 12, C_CREAM, (VIEW_W // 2, y - 10), "center", True)

    def _draw_traps_floor(self, v):
        a = self.assets
        for tr in self.traps:
            if tr.kind == "sierra":
                (x0, y0), (x1, y1) = tr.path           # raíl por el que corre la sierra
                pygame.draw.line(v, (20, 22, 28), (x0 - VX, y0 - VY), (x1 - VX, y1 - VY), 8)
                pygame.draw.line(v, (60, 64, 76), (x0 - VX, y0 - VY), (x1 - VX, y1 - VY), 2)
                img = a.get("t_sierra_on" if tr.on else "t_sierra_off", 3)
                if tr.on:
                    img = pygame.transform.rotate(img, (tr.t * 540) % 360)
                v.blit(img, img.get_rect(center=(tr.pos[0] - VX, tr.pos[1] - VY)))
            else:
                name = {"veneno": "t_veneno", "vent": "t_vent", "runa": "t_runa"}[tr.kind] + ("_on" if tr.on else "_off")
                k = 4 if tr.kind == "veneno" else 3
                img = a.get(name, k)
                v.blit(img, img.get_rect(midbottom=(tr.rect.centerx - VX, tr.rect.bottom - VY + 4)))

    def _draw_gate(self, v):
        r = GATE.move(-VX, -VY)
        if self.cleared:                        # la reja se abre: queda el hueco oscuro y una flecha
            pygame.draw.rect(v, C_DEEP, (r.x + 2, r.y - 4, r.w - 4, 34))
            bob = int(math.sin(self.t * 5) * 3)
            pygame.draw.polygon(v, C_GOLD, [(r.centerx, 52 + bob), (r.centerx - 10, 66 + bob), (r.centerx + 10, 66 + bob)])

    def _draw_pickup(self, v, it):
        a = self.assets
        bob = math.sin(it.t * 4) * 3
        if it.kind == "coin":
            img = a.get("coin", {1: 3, 5: 4, 10: 5}.get(it.value, 4))
        else:
            img = a.get("potion", 4)
        x, y = it.x - VX, it.y - VY
        v.blit(a.shadow, a.shadow.get_rect(center=(x, y + 12)))
        if it.spawn > 0 and int(it.t * 20) % 2:
            return
        v.blit(img, img.get_rect(center=(x, y + bob)))

    def _draw_enemy(self, v, e):
        a = self.assets
        name, k = e.sprite, e.k
        if e.state == "dormant":
            name, k = "prop_cofre", 3 + (2 if e.elite else 0)
        img = a.flash(name, k) if e.flash > 0 else a.get(name, k)
        x, y = e.x - VX, e.y - VY
        if e.kind == "hand" and e.state in ("move", "wind"):      # bajo tierra: un montículo y, al emerger, el aviso
            pygame.draw.ellipse(v, (70, 58, 48), (x - 13, y + 2, 26, 11))
            pygame.draw.ellipse(v, (112, 94, 78), (x - 9, y, 18, 8))
            if e.state == "wind":
                tx, ty = e.dirv[0] - VX, e.dirv[1] - VY
                col = C_RED if int(e.st * 14) % 2 == 0 else (255, 200, 190)
                pygame.draw.circle(v, col, (tx, ty), 46, 2)
                pygame.draw.circle(v, col, (tx, ty), max(4, int(46 * (1 - e.st / 0.8))), 1)
            return
        if e.kind == "gargoyle":                                  # piedra (inmune) o en movimiento; parpadea antes de cambiar
            blink = e.st < 0.6 and int(e.anim * 14) % 2 == 0
            if (e.state == "stone") != blink and e.flash <= 0:
                img = a.stone(name, k)
        if e.kind == "beetle" and e.state == "roll":              # rodando: gira sobre sí mismo
            img = pygame.transform.rotate(img, (e.anim * 700) % 360)
        bob = 0
        sh = pygame.transform.scale(a.shadow, (max(24, e.w), 12))
        if e.kind in ("bat", "ghost"):
            bob = math.sin(e.anim * 9) * 4 - 10
        elif e.kind in ("slime", "serpent", "rat"):
            bob = math.sin(e.anim * 6) * 1.5
        if e.state == "reveal":
            bob = -abs(math.sin(e.st * 20)) * 8
        if e.state == "wind" and e.kind in ("spider", "knight", "toad", "beetle", "gargoyle", "vine"):
            bob = 3
        if e.kind in ("mosquito", "gargoyle") and e.state not in ("dormant", "reveal"):
            bob = math.sin(e.anim * 14) * 3 - 6
        v.blit(sh, sh.get_rect(center=(x, y + e.h / 2 - 2)))
        if self.t < SPAWN_DELAY:
            img = img.copy()
            img.set_alpha(80 + int(80 * math.sin(self.t * 25) ** 2))
        flip = self.player.x < e.x and e.kind in ("knight", "golem", "serpent", "rat", "spider", "mimic", "beetle",
                                                  "gargoyle", "toad", "hand", "larva", "mosquito", "archer")
        if flip and e.flash <= 0:
            img = pygame.transform.flip(img, True, False)
        v.blit(img, img.get_rect(center=(x, y + bob)))
        if e.elite:
            self.ui.text(v, "GIGANTE", "mono", 11, C_GOLD, (x, y - e.h / 2 - 22), "center", True)
        if e.hp < e.maxhp and e.kind not in BOSSES:
            w = 30 if not e.elite else 46
            bx, by = x - w // 2, y - e.h // 2 - 12
            pygame.draw.rect(v, C_DEEP, (bx - 1, by - 1, w + 2, 5))
            pygame.draw.rect(v, C_RED, (bx, by, int(w * max(0, e.hp) / e.maxhp), 3))

    def _draw_player(self, v):
        a = self.assets
        p = self.player
        x, y = p.x - VX, p.y - VY
        if p.invuln > 0 and int(p.invuln * 14) % 2 == 0:
            return
        flip = p.facing < 0
        if p.invuln > INVULN_TIME - 0.28:
            name = "player_hurt"
        elif p.shoot_t > 0:
            name = "player_shoot"
        elif p.moving and int(p.anim * 7) % 2 == 1:
            name = "player_walk"
        else:
            name = "player_idle"
        img = a.get(name, 4, flip)
        v.blit(a.shadow, a.shadow.get_rect(center=(x, y + 24)))
        if name == "player_shoot":      # el cuerpo ocupa 32 px y el arma sobresale
            v.blit(img, (x - 16 if not flip else x - 32, y - 24))
        else:
            v.blit(img, img.get_rect(midbottom=(x, y + 24)))

    def _draw_projectile(self, v, pr):
        a = self.assets
        x, y = pr.x - VX, pr.y - VY
        if pr.kind == "player":
            img = pygame.transform.rotate(a.get("arrow", 3), pr.angle)
            v.blit(img, img.get_rect(center=(x, y)))
        elif pr.kind == "arrow":
            img = a.enemy_arrow(pr.angle)
            v.blit(img, img.get_rect(center=(x, y)))
        elif pr.kind == "orb":
            for i, (tx, ty) in enumerate(pr.trail):
                pygame.draw.circle(v, (150, 60, 50), (tx - VX, ty - VY), 2 + i // 2)
            img = a.get("fireball", 3)
            v.blit(img, img.get_rect(center=(x, y)))
        else:                                   # spore (verde), rock (gris), homing (violeta)
            col = {"spore": (120, 220, 150), "rock": (150, 155, 170), "homing": (196, 150, 255),
                   "phantom": (172, 112, 245), "yoyo": (150, 235, 165)}[pr.kind]
            if pr.kind in ("homing", "phantom"):
                for i, (tx, ty) in enumerate(pr.trail):
                    pygame.draw.circle(v, (110, 80, 170), (tx - VX, ty - VY), 2 + i // 2)
            if pr.kind == "yoyo":                                   # cuerda hasta la mano del sapo
                pygame.draw.line(v, (110, 170, 120), (pr.home[0] - VX, pr.home[1] - VY), (x, y), 2)
            pygame.draw.circle(v, C_DEEP, (x, y), pr.r + 2)
            pygame.draw.circle(v, col, (x, y), pr.r)
            pygame.draw.circle(v, C_CREAM, (x - 2, y - 2), 2)
        if pr.heavy:                                                # bala de jefe: aro blanco (quita 2 corazones)
            pygame.draw.circle(v, (255, 255, 255), (x, y), pr.r + 5, 2)
