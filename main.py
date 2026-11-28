# -*- coding: utf-8 -*-
"""
main.py — PONTO DE ENTRADA do RPG de turno em grid.

Como rodar:
    pip install pygame
    python main.py

Controles (100% mouse, como pedido):
    * Clique num quadrado AZUL  -> andar até lá (o jogo computa célula a célula;
      a cada passo seu, cada inimigo executa UMA ação — fila de turnos).
    * Clique num INIMIGO destacado em VERMELHO (adjacente) -> atacar.
    * Clique na CHAVE / BARRA DE FERRO -> andar até lá e coletar.
    * Clique na PORTA da cela (adjacente, com chave) -> destravar/sair.
    * Clique EM VOCÊ (com a chave) -> destravar as algemas.
    * Durante a cinemática: clique avança as falas.
    * R: reinicia após vitória/derrota. ESC: sai.

Arquitetura (para expansão futura):
    config.py     -> todas as constantes ajustáveis
    grid.py       -> mapa, caminhos (BFS), linha de visão, métricas de metros
    entities.py   -> Player, Guard (IA state-machine), MaskedMan
    items.py      -> itens na grid (chave, barra de ferro)
    cutscene.py   -> motor genérico de cinemáticas in-engine
    game_master.py-> simulador de turnos puro (sem pygame): fila de ações,
                     reavaliação da IA antes de cada ato, condições de fim
    renderer.py   -> desenho (lê o estado, nunca o altera)
"""

import sys
import pygame

from game.config import SCREEN_W, SCREEN_H, FPS
from game.game_master import GameMaster
from game.renderer import Renderer


def main():
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
    pygame.display.set_caption("Cela Zero — RPG de Turno em Grid")
    clock = pygame.time.Clock()

    gm = GameMaster()          # lógica pura
    gm.start()                 # dispara a cinemática de abertura
    view = Renderer(screen, gm)

    running = True
    while running:
        dt = clock.tick(FPS) / 1000.0

        # ---------------------------------------------------------- eventos --
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    running = False
                elif ev.key == pygame.K_r and gm.phase in ('victory', 'defeat'):
                    # reinicia a demo sem recriar a janela
                    gm.__init__()
                    gm.start()
                    view = Renderer(screen, gm)
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                cell = view.mouse_cell(ev.pos)
                if cell is not None:
                    gm.handle_click(cell)   # toda interação nasce do mouse

        # ------------------------------------------------------------ update --
        gm.update(dt)

        # ------------------------------------------------------------- draw ---
        view.draw(pygame.mouse.get_pos())
        pygame.display.flip()

    pygame.quit()
    sys.exit(0)


if __name__ == '__main__':
    main()
