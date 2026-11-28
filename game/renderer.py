# -*- coding: utf-8 -*-
"""
game/renderer.py
================================================================================
DESENHO. Traduz o estado do GameMaster em pixels, SEM alterar lógica nenhuma.

Princípios:
    * Tudo é desenhado a partir da GRID (célula -> retângulo). Se amanhã você
      trocar TILE ou gerar mapas maiores, nada aqui quebra.
    * Movimento suave é só cosmético: `display_cell` interpola (lerp) entre a
      célula anterior e a atual usando o relógio de animação do GM. A LÓGICA
      já mudou instantaneamente; o olho apenas acompanha.
    * Texturas "procedurais" (grade da cela, dados dos guardas, itens) são
      desenhadas com primitivas — zero assets externos, zero dependência de
      arquivos de imagem. Fácil de substituir por sprites no futuro.
================================================================================
"""

import math
import pygame

from .grid import CellType
from .config import (TILE, SCREEN_W, SCREEN_H, BLACK, BG, FLOOR, WALL, DOOR,
                     DOOR_OPEN, HIGHLIGHT_MOVE, HIGHLIGHT_ATTACK, HOVER_COLOR,
                     PICKUP_RING, TEXT_MAIN, TEXT_DIM, HUD_BG, HP_BACK,
                     HP_FRONT, CINEMATIC_BAR)


def lerp(a, b, t):
    return a + (b - a) * t


class Renderer:
    def __init__(self, screen, gm):
        self.screen = screen
        self.gm = gm
        # fontes (pygame.font usa a fonte padrão do SO; troque por .ttf depois)
        pygame.font.init()
        self.f_small = pygame.font.Font(None, 20)
        self.f_med = pygame.font.Font(None, 26)
        self.f_big = pygame.font.Font(None, 40)
        # superfície transparente p/ highlights (alpha global)
        self.overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        # offset para centralizar o mapa na janela
        self.origin_x = max(0, (SCREEN_W - gm.grid.w * TILE) // 2)
        self.origin_y = max(0, (SCREEN_H - gm.grid.h * TILE - 90) // 2)

    # ---------------------------------------------------------- geometria ---
    def cell_rect(self, cell):
        x, y = cell
        return pygame.Rect(self.origin_x + x * TILE, self.origin_y + y * TILE,
                           TILE, TILE)

    def pixel_center(self, entity):
        """Centro visual da entidade, com lerp se ela estiver animando um passo."""
        gm = self.gm
        target = entity.pos
        if gm.anim_entity is entity and id(entity) in gm.prev_pos:
            src = gm.prev_pos[id(entity)]
            t = min(1.0, gm.anim_t / gm.step_seconds)
            t = t * t * (3 - 2 * t)          # smoothstep
            cx = lerp(src[0], target[0], t)
            cy = lerp(src[1], target[1], t)
        else:
            cx, cy = target
        return (self.origin_x + cx * TILE + TILE // 2,
                self.origin_y + cy * TILE + TILE // 2)

    def mouse_cell(self, mouse_pos):
        mx, my = mouse_pos
        gx = (mx - self.origin_x) // TILE
        gy = (my - self.origin_y) // TILE
        if 0 <= gx < self.gm.grid.w and 0 <= gy < self.gm.grid.h:
            return (int(gx), int(gy))
        return None

    # ------------------------------------------------------------ desenho ---
    def draw(self, mouse_pos):
        gm = self.gm
        self.screen.fill(BG)
        self.overlay.fill((0, 0, 0, 0))

        # ---- tiles -----------------------------------------------------------
        for gy in range(gm.grid.h):
            for gx in range(gm.grid.w):
                c = gm.grid.at((gx, gy))
                rect = self.cell_rect((gx, gy))
                if c == CellType.VOID:
                    continue
                elif c == CellType.WALL:
                    pygame.draw.rect(self.screen, WALL, rect)
                    pygame.draw.rect(self.screen, BLACK, rect, 1)
                elif c == CellType.DOOR:
                    pygame.draw.rect(self.screen, DOOR, rect)
                    pygame.draw.circle(self.screen, BLACK, rect.center, 5)
                else:
                    pygame.draw.rect(self.screen, FLOOR, rect)
                    pygame.draw.rect(self.screen, BLACK, rect, 1)

        # ---- grade da cela (por cima do chão, dentro do perímetro) ----------
        self._draw_cell_bars()

        # ---- highlights de movimento (turno do jogador) ----------------------
        if gm.phase == 'play':
            for cell in gm.reachable_cells():
                pygame.draw.rect(self.overlay, HIGHLIGHT_MOVE,
                                 self.cell_rect(cell).inflate(-6, -6), border_radius=6)
            hover = self.mouse_cell(mouse_pos)
            if hover:
                pygame.draw.rect(self.overlay, HOVER_COLOR,
                                 self.cell_rect(hover).inflate(-4, -4), border_radius=6)
            # alvos de ataque destacados em vermelho
            for g in gm.targets_in_range():
                pygame.draw.rect(self.overlay, HIGHLIGHT_ATTACK,
                                 self.cell_rect(g.pos).inflate(-2, -2), width=3)
        self.screen.blit(self.overlay, (0, 0))

        # ---- itens -------------------------------------------------------------
        now = pygame.time.get_ticks() / 1000.0
        for it in gm.items:
            if it.taken or getattr(it, 'hidden', False):
                continue
            r = self.cell_rect(it.pos)
            pulse = 4 + int(2 * math.sin(now * 4))
            pygame.draw.circle(self.screen, PICKUP_RING, r.center, pulse + 8, 2)
            self._draw_item_icon(it, r.center)

        # ---- entidades ---------------------------------------------------------
        if gm.masked and gm.masked.alive:
            self._draw_figure(self.pixel_center(gm.masked), gm.masked.color, mask=True)
        for g in gm.enemies:
            if g.alive:
                self._draw_guard(g)
            else:
                self._draw_corpse(g)
        if gm.player.alive:
            self._draw_player()

        # ---- números flutuantes --------------------------------------------------
        for f in gm.floats:
            r = self.cell_rect(f['cell'])
            alpha = max(0, int(255 * (1 - f['t'])))
            col = (255, 90, 90, alpha) if f['red'] else (255, 230, 120, alpha)
            srf = self.f_med.render(f['text'], True, col[:3])
            srf.set_alpha(alpha)
            self.screen.blit(srf, (r.centerx - srf.get_width() // 2,
                                   r.centery - 20 - int(30 * f['t'])))

        # ---- HUD -------------------------------------------------------------------
        self._draw_hud()

        # ---- cinemática (letterbox + legenda) ----------------------------------------
        if gm.phase == 'cutscene':
            self._draw_cutscene()
        elif gm.phase in ('victory', 'defeat'):
            self._draw_endcard()

    # ------------------------------------------------------- auxiliares -----
    def _draw_cell_bars(self):
        """Desenha barras verticais simulando a grade da porta da cela quando
        ela ainda está FECHADA (a célula da própria porta já é marrom)."""
        gm = self.gm
        if gm.grid.at(gm.DOOR_CELL) != CellType.DOOR:
            return
        r = self.cell_rect(gm.DOOR_CELL)
        for i in range(1, 5):
            xx = r.left + i * TILE // 5
            pygame.draw.line(self.screen, (180, 180, 190), (xx, r.top + 4),
                             (xx, r.bottom - 4), 2)

    def _draw_item_icon(self, it, center):
        if it.id == 'key':
            pygame.draw.circle(self.screen, it.color, center, 5, 2)
            pygame.draw.line(self.screen, it.color,
                             (center[0] + 4, center[1]), (center[0] + 12, center[1]), 2)
            pygame.draw.line(self.screen, it.color,
                             (center[0] + 10, center[1]), (center[0] + 10, center[1] + 5), 2)
        elif it.id == 'iron_bar':
            pygame.draw.line(self.screen, it.color,
                             (center[0] - 12, center[1] + 6), (center[0] + 12, center[1] - 6), 4)

    def _draw_figure(self, center, color, mask=False):
        """Boneco minimalista: corpo redondo + cabeça. `mask=True` => rosto branco."""
        x, y = center
        pygame.draw.circle(self.screen, color, (x, y + 6), 12)          # corpo
        pygame.draw.circle(self.screen, BLACK, (x, y + 6), 12, 2)
        head_col = (240, 240, 240) if mask else tuple(min(255, c + 40) for c in color)
        pygame.draw.circle(self.screen, head_col, (x, y - 10), 8)      # cabeça
        pygame.draw.circle(self.screen, BLACK, (x, y - 10), 8, 2)
        if mask:
            pygame.draw.line(self.screen, BLACK, (x - 6, y - 11), (x + 6, y - 11), 2)

    def _draw_player(self):
        gm = self.gm
        p = gm.player
        c = self.pixel_center(p)
        self._draw_figure(c, p.color)
        if p.shackled:
            # correntes nos pulsos
            pygame.draw.lines(self.screen, (200, 200, 210), False,
                              [(c[0] - 12, c[1] + 2), (c[0] - 6, c[1] + 8),
                                (c[0], c[1] + 2), (c[0] + 6, c[1] + 8),
                                (c[0] + 12, c[1] + 2)], 2)
        if p.weapon == 'iron_bar':
            pygame.draw.line(self.screen, (170, 170, 180),
                             (c[0] + 8, c[1] + 12), (c[0] + 20, c[1] - 6), 3)

    def _draw_guard(self, g):
        gm = self.gm
        c = self.pixel_center(g)
        self._draw_figure(c, g.color)
        # indicador de estado da IA (feedback honesto pro jogador)
        tag = {'PATROL': '', 'HUNT': '!', 'ATTACK': 'X'}[g.state]
        if tag:
            srf = self.f_big.render(tag, True, (255, 210, 80) if tag == '!' else (255, 90, 90))
            self.screen.blit(srf, (c[0] - srf.get_width() // 2, c[1] - 42))
        # os guardas jogam dados quando patrulham perto um do outro (flavor)
        other_alive = [e for e in gm.enemies if e is not g and e.alive]
        if g.state == 'PATROL' and other_alive and \
                gm.grid.chebyshev(g.pos, other_alive[0].pos) <= 3:
            self._draw_dice(c)

    def _draw_dice(self, center):
        dx, dy = center[0] - 4, center[1] + 16
        pygame.draw.rect(self.screen, (235, 235, 235), (dx, dy, 9, 9), border_radius=2)
        pygame.draw.rect(self.screen, BLACK, (dx, dy, 9, 9), 1, border_radius=2)
        pygame.draw.circle(self.screen, BLACK, (dx + 4, dy + 4), 1)

    def _draw_corpse(self, g):
        c = self.pixel_center(g)
        pygame.draw.circle(self.screen, (90, 40, 40), (c[0], c[1] + 8), 10)
        pygame.draw.line(self.screen, (60, 30, 30), (c[0] - 14, c[1] + 14),
                         (c[0] + 14, c[1] + 14), 3)

    # --------------------------------------------------------------- HUD ----
    def _draw_hud(self):
        gm = self.gm
        bar = pygame.Rect(0, SCREEN_H - 90, SCREEN_W, 90)
        pygame.draw.rect(self.screen, HUD_BG, bar)
        pygame.draw.line(self.screen, BLACK, bar.topleft, bar.topright, 2)

        # vida
        p = gm.player
        hp_w = 220
        pygame.draw.rect(self.screen, HP_BACK, (16, bar.top + 10, hp_w, 16), border_radius=4)
        frac = max(0, p.hp / p.max_hp) if p.max_hp else 0
        pygame.draw.rect(self.screen, HP_FRONT,
                         (16, bar.top + 10, int(hp_w * frac), 16), border_radius=4)
        self.screen.blit(self.f_small.render(
            f"HP {p.hp}/{p.max_hp}", True, TEXT_MAIN), (16 + hp_w + 10, bar.top + 10))

        status = []
        status.append("algemado" if p.shackled else "livre")
        status.append("chave ✓" if p.has_key else "sem chave")
        if p.weapon == 'iron_bar':
            status.append("barra de ferro ✓")
        self.screen.blit(self.f_small.render(" · ".join(status), True, TEXT_DIM),
                         (16, bar.top + 32))
        self.screen.blit(self.f_small.render(
            f"percorrido: {gm.meters_walked:.1f} m   turnos: {gm.turn_count}",
            True, TEXT_DIM), (16, bar.top + 52))

        # objetivo
        obj = self.f_med.render("OBJETIVO: " + gm.objective, True, (255, 230, 120))
        self.screen.blit(obj, (SCREEN_W - obj.get_width() - 16, bar.top + 8))

        # log narrativo
        for i, line in enumerate(gm.log_lines[-3:]):
            txt = self.f_small.render(line, True, TEXT_MAIN)
            self.screen.blit(txt, (SCREEN_W - txt.get_width() - 16,
                                   bar.top + 36 + i * 17))

    # -------------------------------------------------------- CINEMÁTICA ----
    def _draw_cutscene(self):
        gm = self.gm
        line = gm.cutscene.current
        # letterbox
        pygame.draw.rect(self.screen, CINEMATIC_BAR, (0, 0, SCREEN_W, 70))
        pygame.draw.rect(self.screen, CINEMATIC_BAR, (0, SCREEN_H - 150, SCREEN_W, 150))
        if line:
            text = line[1]
            srf = self.f_med.render(text, True, TEXT_MAIN)
            self.screen.blit(srf, ((SCREEN_W - srf.get_width()) // 2, SCREEN_H - 120))
            hint = self.f_small.render("[clique para continuar]", True, TEXT_DIM)
            self.screen.blit(hint, ((SCREEN_W - hint.get_width()) // 2, SCREEN_H - 84))

    def _draw_endcard(self):
        gm = self.gm
        veil = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 170))
        self.screen.blit(veil, (0, 0))
        win = gm.phase == 'victory'
        title = self.f_big.render("VOCÊ VENCEU" if win else "VOCÊ CAIU",
                                  True, (120, 255, 120) if win else (255, 100, 100))
        sub = self.f_med.render("Demo concluída — o jogo continua num próximo capítulo."
                                if win else "Os guardas foram rápidos demais.",
                                True, TEXT_MAIN)
        tip = self.f_small.render("[R] para recomeçar", True, TEXT_DIM)
        cx = lambda s: (SCREEN_W - s.get_width()) // 2
        self.screen.blit(title, (cx(title), SCREEN_H // 2 - 60))
        self.screen.blit(sub, (cx(sub), SCREEN_H // 2 - 10))
        self.screen.blit(tip, (cx(tip), SCREEN_H // 2 + 30))
