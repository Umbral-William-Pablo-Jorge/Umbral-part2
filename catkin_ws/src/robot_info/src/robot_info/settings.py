"""Constantes, tablas de datos y funciones puras de UMBRAL (sin estado mutable)."""
import math
import os
import random

import pygame


def find_assets_dir():
    """Carpeta assets/ del paquete: con ROS la da rospkg; sin ROS se busca junto al paquete."""
    try:
        import rospkg
        return os.path.join(rospkg.RosPack().get_path("robot_info"), "assets")
    except Exception:
        here = os.path.dirname(os.path.abspath(__file__))              # .../robot_info/src/robot_info
        for up in ("..", "../..", "../../.."):
            cand = os.path.normpath(os.path.join(here, up, "assets"))
            if os.path.isdir(cand):
                return cand
        return os.path.join(here, "assets")


# ----------------------------------------------------------------------------
# Constantes generales
# ----------------------------------------------------------------------------
W, H = 1280, 800                  # tamaño de pantalla (relación 16:10)
FPS = 60
ASSETS = ""   # se resuelve justo debajo (carpeta assets/ del paquete)

# Paleta del diseño
C_BG = (16, 17, 22)
C_DEEP = (9, 11, 16)
C_PANEL = (27, 30, 40)
C_BTN = (37, 41, 54)
C_BORDER = (66, 70, 86)
C_STONE = (69, 74, 84)
C_STONE_D = (48, 52, 60)
C_FLOOR = (34, 38, 46)
C_PURPLE = (167, 124, 245)        # identidad
C_PURPLE_L = (221, 198, 255)
C_PURPLE_BTN = (88, 56, 145)
C_GOLD = (235, 193, 106)          # recompensa
C_RED = (239, 121, 110)           # peligro
C_CREAM = (242, 237, 226)
C_MUTED = (139, 144, 160)
C_DIM = (91, 97, 111)

# Reglas de la campaña (valores del diseño)
START_HP = 4
MAX_HP_CAP = 8
BASE_DAMAGE = 10.0
BASE_SPEED = 180.0                # px/s
BASE_RATE = 2.0                   # disparos/s
INVULN_TIME = 0.8                 # s tras recibir un impacto
HIT_PENALTY = 60                  # puntos perdidos por impacto
PTS_KILL, PTS_ROOM, PTS_ITEM = 90, 100, 10
SPAWN_DELAY = 0.9                 # s en que los enemigos "aparecen" sin actuar
BLOCK_LEVELS = 9                  # niveles por fondo
ENDLESS_BOSS_EVERY = 6            # en el modo infinito, un jefe cada 6 niveles
CAMPAIGN_LEVELS = 27              # 3 fondos x 9 niveles; después, modo infinito
SAVE_VERSION = 2
NUM_SLOTS = 3

# Geometría: el fondo de 1280x800 (píxel de 4 px) se escala x0,75 (píxel de 3 px, división exacta)
VX, VY = 16, 134                  # origen del fondo en pantalla
VIEW_W, VIEW_H = 960, 600
ARENA = pygame.Rect(52, 170, 888, 528)       # suelo interior
GATE = pygame.Rect(454, 140, 84, 50)         # reja de salida (sólida mientras hay enemigos)
DOOR_TRIGGER = pygame.Rect(460, 170, 72, 24)
PLAYER_START = (496, 641)
CELL = 48                         # baldosa de suelo en pantalla (64 px del fondo x0,75)
GRID_X0, GRID_Y0 = 64, 182        # origen de la rejilla de muros (alineada con las baldosas)
GCOLS, GROWS = 18, 10

# ----------------------------------------------------------------------------
# Campaña: 3 bloques de 9 niveles (un fondo cada uno) y después modo infinito
# ----------------------------------------------------------------------------
BIOMES = [
    dict(key="cripta", name="Cripta de piedra", short="CRIPTA", bg="bg_cripta.png", carpet=False,
         singles=["prop_columna"] * 5 + ["prop_barril"] * 2 + ["prop_urna"],
         names=[("El despertar", "La primera puerta", "Aprende a apuntar"),
                ("El pasillo hueco", "Sombras que acechan", "Más murciélagos"),
                ("La guardia", "Pasos en la penumbra", "Ratas y arqueros funerarios"),
                ("Las criptas bajas", "El aire se espesa", "Muros y sierras"),
                ("Los nichos", "No bajes la guardia", "Golems de piedra"),
                ("El osario", "Huesos que disparan", "Bolas moradas que atraviesan muros"),
                ("La cámara de ceniza", "Polvo y arqueros", "Arqueros y golems"),
                ("El último pasillo", "Casi sin luz", "Menos espacio para esquivar"),
                ("El Sepulturero", "Cavó tu tumba hace años", "Jefe: Sepulturero colosal")]),
    dict(key="catacumbas", name="Catacumbas verdes", short="CATACUMBAS", bg="bg_catacumbas.png", carpet=False,
         singles=["prop_columna", "prop_cristal", "prop_setas", "prop_urna", "prop_setas"],
         names=[("Raíces y niebla", "El verde que respira", "Arañas de tumba"),
                ("Galería de musgo", "Algo se arrastra", "Hongos que escupen esporas"),
                ("Túnel de esporas", "No respires hondo", "Sapos que lanzan yoyós"),
                ("El criadero", "Mil patas en la oscuridad", "Escarabajos acorazados"),
                ("Cripta luminiscente", "Luz que no es amiga", "Plantas carnívoras"),
                ("El pantano", "Croar en la niebla", "Mosquitos y sapos"),
                ("El invernadero", "Todo está vivo", "Runas explosivas"),
                ("Raíz madre", "Algo respira bajo el suelo", "Veneno por todas partes"),
                ("La Matriarca", "Todo nace de sus esporas", "Jefe: Matriarca de esporas")]),
    dict(key="santuario", name="Santuario del rey", short="SANTUARIO", bg="bg_santuario.png", carpet=True,
         singles=["prop_columna", "prop_columna", "prop_brasero", "prop_cristal", "prop_urna"],
         names=[("El umbral del rey", "Una alfombra roja", "Serpientes y acólitos"),
                ("Salón de estandartes", "Cenizas y brasas", "Caballeros y un cofre traidor"),
                ("Pasillo de fuego", "El calor aprieta", "Respiraderos y espectros"),
                ("La capilla", "Los muros recuerdan", "Golems de piedra"),
                ("El altar arcano", "Magia sin dueño", "Sierras circulares"),
                ("La guardia real", "Acero y llamas", "Todo a la vez"),
                ("Antesala del trono", "Casi puedes verlo", "Runas por el suelo"),
                ("Escalera del trono", "Sin vuelta atrás", "La última defensa"),
                ("El Rey del umbral", "Él te estaba esperando", "Jefe final: invoca gárgolas")]),
]
ABISMO_NAMES = [("El abismo", "Más hondo", "Cada nivel pesa más"), ("Pasillo sin fin", "Nadie volvió", "Todo se acelera"),
                ("La caída", "Sin suelo", "Más enemigos"), ("Eco de huesos", "Lo que queda", "Sin tregua"),
                ("Sombra larga", "No hay salida", "Más rápido"), ("El pozo", "Y sigue", "Más fuerte"),
                ("Ceniza y niebla", "Resiste", "Cada vez peor"), ("La grieta", "Una más", "Nada es seguro"),
                ("El guardián", "Alguien te espera", "Un guardián bloquea el paso")]

COMP = [  # enemigos por nivel local (1-9) de cada bloque; "x+" = élite; los jefes ocupan el nivel 9 de cada bloque
    # Ronda 1 · Cripta: ratas y murciélagos son su emblema; llegan arqueros funerarios y golems
    [dict(slime=2, bat=1, skeleton=1), dict(slime=2, bat=2, skeleton=1),
     dict(slime=1, rat=2, bat=1, skeleton=1, archer=1), dict(slime=2, rat=2, bat=1, skeleton=1, archer=1),
     dict(slime=1, rat=1, bat=2, skeleton=2, archer=1, golem=1), dict(rat=2, bat=2, skeleton=1, archer=2, golem=1),
     dict(slime=2, rat=2, skeleton=2, archer=2, golem=1), dict(slime=1, rat=2, bat=2, skeleton=1, archer=2, golem=2),
     {"sepulturero": 1, "golem": 1, "hand": 3}],
    # Ronda 2 · Catacumbas: bichos y plantas (y el espectro)
    [dict(spider=2, larva=3, mushroom=1), dict(spider=2, mosquito=3, mushroom=1),
     dict(toad=2, spider=2, mushroom=2), dict(beetle=1, spider=2, larva=3, mushroom=2),
     dict(ghost=1, toad=2, vine=2, mushroom=1, spider=1, beetle=1), dict(ghost=2, mosquito=3, toad=2, vine=1, mushroom=1, beetle=1),
     dict(ghost=2, beetle=1, toad=2, vine=2, larva=2, mosquito=1), dict(ghost=2, toad=2, mosquito=2, vine=2, mushroom=1, beetle=1),
     {"matriarca": 1, "larva": 4}],
    # Ronda 3 · Santuario: la más dura
    [dict(serpent=3, acolyte=2, skeleton=2), dict(serpent=2, knight=1, mimic=1, acolyte=2, skeleton=2),
     dict(serpent=3, knight=1, ghost=2, skeleton=2), dict(golem=1, serpent=2, acolyte=2, ghost=2, skeleton=2),
     dict(golem=1, knight=2, serpent=2, acolyte=2, ghost=2, mimic=1), dict(golem=2, serpent=3, acolyte=2, knight=2, skeleton=2),
     dict(golem=2, knight=2, serpent=3, ghost=2, acolyte=2), dict(golem=3, knight=2, serpent=3, ghost=2, acolyte=2),
     {"boss": 1, "skeleton": 2}],
]
BOSS_SPR = {"boss": ("boss_reposo", "boss_ataque", "boss_furia"),
            "sepulturero": ("sep_reposo", "sep_ataque", "sep_furia"),
            "matriarca": ("mat_reposo", "mat_ataque", "mat_furia")}
BOSS_NAME = {"boss": "REY DEL UMBRAL", "sepulturero": "SEPULTURERO COLOSAL", "matriarca": "MATRIARCA DE ESPORAS"}
BOSS_SUMMON = {"boss": (("skeleton", 2, 6, True), ("gargoyle", 1, 4, True)),
               "sepulturero": (("hand", 4, 12, True), ("golem", 1, 3, False)),
               "matriarca": (("larva", 2, 6, True),)}
BOSS_SUMMON_EVERY = {"boss": 9.0, "sepulturero": 8.0, "matriarca": 12.0}
BOSSES = set(BOSS_SPR)


def level_info(L):
    """Datos del nivel global L (1..27 campaña, >27 modo infinito)."""
    if L <= CAMPAIGN_LEVELS:
        b, local = (L - 1) // BLOCK_LEVELS, (L - 1) % BLOCK_LEVELS + 1
        info = dict(L=L, biome=b, local=local, endless=False, depth=0)
        name, title, news = BIOMES[b]["names"][local - 1]
    else:
        depth = L - CAMPAIGN_LEVELS
        b = random.Random(L * 7919 + 13).randrange(len(BIOMES))
        info = dict(L=L, biome=b, local=(depth - 1) % BLOCK_LEVELS + 1, endless=True, depth=depth)
        name, title, news = ABISMO_NAMES[(depth - 1) % len(ABISMO_NAMES)]
    info.update(name=name, title=title, news=news)
    # un jefe al final de cada bloque (9, 18, 27) y un jefe o guardián cada 9 niveles en el modo infinito
    info["boss"] = L % BLOCK_LEVELS == 0 if L <= CAMPAIGN_LEVELS else info["depth"] % ENDLESS_BOSS_EVERY == 0
    info["miniboss"] = False
    return info


def level_label(info):
    if info["endless"]:
        return f"Abismo · nivel {info['L']}"
    return f"{BIOMES[info['biome']]['name']} · sala {info['local']:02d} / {BLOCK_LEVELS:02d}"


# Dificultad elegida en la pantalla inicial (servicio /difficulty): multiplicadores de vida, velocidad y cadencia
DIFFICULTY_LEVELS = ("easy", "medium", "hard")
DEFAULT_DIFFICULTY = "medium"
DIFFICULTY_SCALE = {"easy": (0.70, 0.85, 0.80), "medium": (1.0, 1.0, 1.0), "hard": (1.40, 1.15, 1.30)}


def difficulty(L, mode=DEFAULT_DIFFICULTY):
    """(multiplicador de vida, de velocidad, de cadencia de disparo) del nivel L y la dificultad elegida."""
    hp, sp, fm = 1 + 0.035 * (L - 1), min(1.5, 1 + 0.010 * (L - 1)), min(2.2, 1 + 0.020 * (L - 1))
    if L > 2 * BLOCK_LEVELS:          # ronda 3 y modo infinito: más vida, más rápidos y disparan más a menudo
        hp, sp, fm = hp * 1.35, min(1.6, sp * 1.08), min(2.5, fm * 1.15)
    khp, ksp, kfm = DIFFICULTY_SCALE.get(mode, DIFFICULTY_SCALE[DEFAULT_DIFFICULTY])
    return hp * khp, sp * ksp, fm * kfm


GIANT_KINDS = ["slime", "bat", "skeleton", "acolyte", "rat", "spider", "ghost", "serpent", "mimic",
               "knight", "golem", "beetle", "toad", "archer", "mosquito"]
KIND_NAME = {"slime": "BABA", "bat": "MURCIÉLAGO", "skeleton": "ESQUELETO", "acolyte": "ACÓLITO", "rat": "RATA",
             "spider": "ARAÑA", "ghost": "ESPECTRO", "serpent": "SERPIENTE", "mimic": "MÍMICO", "knight": "CABALLERO",
             "golem": "GOLEM", "beetle": "ESCARABAJO", "toad": "SAPO", "archer": "ARQUERO", "mosquito": "MOSQUITO"}


def _random_mix(n, depth, rnd):
    """Monstruos aleatorios de todo el bestiario (la gárgola sólo aparece en la sala del Rey)."""
    w = dict(slime=2, bat=2, skeleton=2, acolyte=2, rat=2, spider=2, mushroom=1, mimic=1, archer=1.5,
             ghost=1.5 + depth / 20, serpent=1.5 + depth / 20, knight=1 + depth / 15, golem=0.8 + depth / 20,
             hand=1.5, larva=1.5, mosquito=1.5, toad=1.2, vine=1, beetle=1 + depth / 25)
    out = {}
    for k in rnd.choices(list(w), list(w.values()), k=n):
        out[k] = out.get(k, 0) + 1
    return out


def compose_enemies(info, rnd):
    if not info["endless"]:
        return dict(COMP[info["biome"]][info["local"] - 1])
    d = info["depth"]
    n = min(16, 8 + d // 2)
    if info["boss"]:                              # cada 6 niveles: un jefe de verdad o un monstruo gigante
        if rnd.random() < 0.5:
            lead = {("boss", "sepulturero", "matriarca")[rnd.randrange(3)]: 1}
        else:
            lead = {rnd.choice(GIANT_KINDS) + "+": 1}
        return {**lead, **_random_mix(max(4, n // 2), d, rnd)}
    return _random_mix(n, d, rnd)


ENEMY = {  # hp base, velocidad base, moneda, hitbox, sprite, escala (x píxel lógico)
    "slime": dict(hp=30, speed=62, coin=5, size=(40, 24), spr="slime", k=4),
    "bat": dict(hp=20, speed=118, coin=5, size=(40, 22), spr="bat", k=4),
    "skeleton": dict(hp=30, speed=52, coin=10, size=(30, 40), spr="skeleton", k=4),
    "acolyte": dict(hp=40, speed=44, coin=10, size=(40, 36), spr="acolyte", k=4),
    "rat": dict(hp=14, speed=150, coin=5, size=(34, 24), spr="e_rata", k=3),
    "spider": dict(hp=34, speed=85, coin=5, size=(40, 30), spr="e_arana", k=3),
    "mushroom": dict(hp=50, speed=0, coin=10, size=(34, 34), spr="e_hongo", k=3),
    "ghost": dict(hp=45, speed=50, coin=10, size=(34, 40), spr="e_espectro", k=3),
    "serpent": dict(hp=40, speed=80, coin=10, size=(26, 40), spr="e_serpiente", k=3),
    "mimic": dict(hp=70, speed=125, coin=10, size=(36, 36), spr="e_mimico", k=3),
    "knight": dict(hp=110, speed=52, coin=10, size=(44, 46), spr="e_caballero", k=3),
    "golem": dict(hp=160, speed=36, coin=10, size=(52, 52), spr="e_golem", k=4),
    "boss": dict(hp=2250, speed=42, coin=10, size=(96, 110), spr="boss_reposo", k=5),
    # Bestiario II
    "vine": dict(hp=60, speed=0, coin=10, size=(34, 40), spr="e2_enredadera", k=3),
    "beetle": dict(hp=90, speed=60, coin=10, size=(46, 44), spr="e2_escarabajo", k=3),
    "gargoyle": dict(hp=70, speed=45, coin=10, size=(40, 40), spr="e2_gargola", k=3),
    "larva": dict(hp=12, speed=95, coin=5, size=(28, 22), spr="e2_larva", k=2),
    "hand": dict(hp=24, speed=170, coin=5, size=(26, 32), spr="e2_mano", k=2),
    "mosquito": dict(hp=10, speed=140, coin=5, size=(26, 26), spr="e2_mosquito", k=2),
    "toad": dict(hp=60, speed=70, coin=10, size=(40, 30), spr="e2_sapo", k=3),
    "archer": dict(hp=35, speed=55, coin=10, size=(32, 44), spr="e2_arquero", k=3),
    "sepulturero": dict(hp=1350, speed=40, coin=10, size=(100, 115), spr="sep_reposo", k=4),
    "matriarca": dict(hp=1500, speed=34, coin=10, size=(110, 110), spr="mat_reposo", k=4),
}

UPGRADES = {
    "dano": dict(name="Filo del umbral", stat="Daño +25%", price=100,
                 desc="Cada proyectil causa más daño. Ideal para enemigos resistentes."),
    "cadencia": dict(name="Pulso veloz", stat="Cadencia +20%", price=80,
                     desc="Reduce el intervalo entre disparos al mantener pulsada la tecla K."),
    "velocidad": dict(name="Paso espectral", stat="Velocidad +15%", price=70,
                      desc="Muévete más rápido para esquivar trampas y proyectiles."),
    "vida": dict(name="Corazón ancestral", stat="Vida máxima +1", price=60,
                 desc="Añade un corazón máximo y recupera 1 de vida."),
    "multi": dict(name="Flecha gemela", stat="Multidisparo +1", price=140,
                  desc="Lanza un proyectil más en cada disparo."),
    "cura": dict(name="Bálsamo del umbral", stat="Cura +2 corazones", price=50,
                 desc="Recupera 2 corazones al instante. Útil cuando la cripta aprieta."),
}
UPGRADE_WORD = {"dano": "daño", "cadencia": "cadencia", "velocidad": "velocidad",
                "vida": "vida", "multi": "multidisparo", "cura": "bálsamo"}
SHOP_STOCK = [["vida", "multi", "cadencia"], ["dano", "velocidad", "vida"]]
MULTI_ANGLES = {1: [0], 2: [-6, 6], 3: [-12, 0, 12]}
MAX_MULTI = 3


def reference_max_score():
    """Puntuación de referencia de la campaña (27 salas + todos los enemigos de la tabla COMP, sin penalizaciones).
    GetUserScore la usa para convertir la puntuación final en un porcentaje (con tope del 100 %)."""
    enemies = sum(sum(room.values()) for block in COMP for room in block)
    return enemies * PTS_KILL + CAMPAIGN_LEVELS * PTS_ROOM


ASSETS = find_assets_dir()


def fmt_int(n):
    return f"{int(n):,}".replace(",", ".")


def fmt_num(x):
    s = f"{x:.1f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def fmt_time(t):
    t = int(t)
    return f"{t // 60:02d}:{t % 60:02d}"
