"""Ventana y pantalla: creación de la ventana, reloj de FPS y cierre."""
import pygame

from .settings import FPS, H, W


class Display(object):
    """Gestiona una ventana de pygame (la del juego y la del nodo de control usan esta misma clase)."""

    def __init__(self, title, size=(W, H), fps=FPS, scaled=True):
        pygame.init()
        pygame.display.set_caption(title)
        flags = (pygame.SCALED | pygame.RESIZABLE) if scaled else 0
        self.size = size
        self.fps = fps
        self.screen = pygame.display.set_mode(size, flags)
        self.clock = pygame.time.Clock()
        self.closed = False

    def set_icon(self, surface):
        try:
            pygame.display.set_icon(surface)
        except Exception:
            pass

    def tick(self):
        """Espera al siguiente fotograma (FPS estables) y devuelve los segundos transcurridos."""
        return min(self.clock.tick(self.fps) / 1000.0, 1 / 30)

    def pump(self):
        """Atiende los eventos de la ventana. El teclado NO se lee aquí: es cosa del nodo de control.
        Devuelve False cuando el usuario cierra la ventana."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.closed = True
        return not self.closed

    def flip(self):
        pygame.display.flip()

    def close(self):
        pygame.quit()
