# -*- coding: utf-8 -*-
"""
game/config.py
================================================================================
CENTRAL DE CONFIGURAÇÃO DO JOGO (constantes globais).

TUDO que é "ajustável" no jogo mora aqui. Se no futuro você quiser mudar o
tamanho da grid, a velocidade da animação, cores, balanceamento de combate,
etc., mude AQUI e o jogo inteiro reage — nenhum outro arquivo deve guardar
números "mágicos" soltos.

Convenção do projeto:
    - Grid = o tabuleiro quadrado onde TUDO acontece (movimento, combate, IA).
    - 1 célula da grid = 1,5 metros no mundo real (regra do design do jogo).
    - Na diagonal também andamos 1 célula, mas isso representa ~1,0 metro
      (a distância geométrica real da diagonal seria ~2,12m; o jogo "encurta"
      a diagonal para 1,0m — decisão de design pedida no briefing).
================================================================================
"""

# ------------------------------------------------------------------ JANELA ---
SCREEN_W = 960                 # largura da janela em pixels
SCREEN_H = 600                 # altura da janela em pixels
FPS = 60                       # quadros por segundo do loop principal

# -------------------------------------------------------------------- GRID ---
TILE = 48                      # lado de cada célula da grid, em pixels
METERS_PER_ORTHOGONAL = 1.5    # quantos metros o personagem anda em 1 passo ortogonal
METERS_PER_DIAGONAL = 1.0      # quantos metros ele anda em 1 passo na diagonal
GRID_STEP_SECONDS = 0.16       # duração ANIMADA de cada passo de 1 célula
                               # (a "fila de ações" espera cada passo terminar)

# -------------------------------------------------------------- COMBATE -----
PLAYER_MAX_HP = 30             # vida máxima do protagonista
GUARD_MAX_HP = 18              # vida máxima de cada guarda
DAMAGE_BAREHANDS = (2, 4)      # dano corpo-a-corpo do jogador (min, max)
DAMAGE_IRON_BAR = (5, 8)       # dano do jogador EMPUNHANDO a barra de ferro
DAMAGE_GUARD = (3, 5)          # dano de cada golpe dos guardas
ATTACK_RANGE = 1               # alcance de ataque em células (adjacência, inclusive diagonal)
AI_DETECT_RANGE = 7            # raio de visão dos inimigos (em células, Chebyshev)
                               # -> se o jogador entrar nesse raio, a IA REAVALIA
                               #    suas prioridades ANTES de agir (fila de ações)

# ------------------------------------------------------------------- CORES ---
# Nomeadas para facilitar uma futura troca de tema / paleta completa.
BLACK   = (10, 10, 14)
BG      = (24, 26, 34)         # fundo vazio (fora das paredes)
FLOOR   = (58, 62, 78)         # chão navegável
WALL    = (30, 32, 42)         # parede sólida (bloqueia movimento E visão)
DOOR    = (120, 84, 46)        # porta fechada (bloqueia; destravável com chave)
DOOR_OPEN = (70, 100, 70)      # porta aberta (já passou por ela)
HIGHLIGHT_MOVE   = (80, 160, 255, 70)   # azul: célula alcançável neste turno
HIGHLIGHT_ATTACK = (255, 80, 80, 70)    # vermelho: inimigo dentro do alcance
HOVER_COLOR      = (255, 255, 255, 90)  # branco: célula sob o mouse
KEY_COLOR   = (240, 200, 60)   # a chave atirada pelo homem mascarado
BAR_COLOR   = (150, 150, 160)  # barra de ferro (arma improvisada)
PICKUP_RING = (255, 230, 120)  # anel pulsante indicando item coletável
PLAYER_COLOR = (90, 200, 255)  # herói
GUARD_COLOR  = (210, 70, 70)   # guardas
MASKED_COLOR = (230, 230, 230) # homem mascarado (cinza pálido, fantasmagórico)

# HUD / textos
HUD_BG     = (16, 18, 24)
TEXT_MAIN  = (235, 235, 235)
TEXT_DIM   = (150, 155, 170)
HP_BACK    = (70, 20, 20)
HP_FRONT   = (220, 70, 70)
CINEMATIC_BAR = (0, 0, 0)      # barras pretas de letterbox da cinemática
