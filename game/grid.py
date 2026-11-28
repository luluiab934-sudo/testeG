# -*- coding: utf-8 -*-
"""
game/grid.py
================================================================================
O CORAÇÃO DO SISTEMA: o mapa em GRID.

Regras de design (fixadas no briefing):
    * Todo o jogo é 100% baseado na grid — movimento, combate, IA, itens.
    * Cada célula ortogonal vale 1,5 m; cada diagonal vale 1,0 m.
      Ou seja, para efeitos de ANIMAÇÃO e CUSTO, uma célula = um passo,
      mas a "distância percorrida" anunciada no HUD usa os metros reais.
    * Paredes bloqueiam movimento E linha de visão.
    * Portas fechadas bloqueiam; podem ser abertas por script/itens.

Funções importantes daqui:
    * Grid.neighbors / walkable_neighbors -> vizinhos de uma célula.
    * Grid.path(from, to)                 -> menor caminho (BFS) célula a célula.
        - O BFS usa 4 direções + diagonais SEM "cortar quina" de parede
          (exige que as duas células ortogonais adjacentes à diagonal sejam
          livres). Isso evita animações atravessando cantos de muro.
        - O caminho é devolvido como FILA de células; o GameMaster vai
          consumindo essa fila UMA célula por vez — é isso que permite às
          entidades reagirem a cada passo (fila de ações do turno).
    * Grid.chebyshev(a, b)                -> distância em "nº de passos de rei"
        (usado p/ alcance de ataque e raio de visão, pois andar na diagonal
         conta como 1 passo).
================================================================================
"""

from collections import deque


class CellType:
    """Tipos de célula. Enumeramos com ints simples para serializar fácil."""
    VOID   = 0   # fora do mapa / nada (intransponível, invisível)
    FLOOR  = 1   # chão livre
    WALL   = 2   # parede sólida
    DOOR   = 3   # porta fechada (pode virar FLOOR via open_door)


# Custo "de mundo real" de pisar em 1 célula, em metros (para o HUD/narração)
METRICS_ORTHOGONAL = 1.5
METRICS_DIAGONAL = 1.0


class Grid:
    def __init__(self, width, height):
        self.w = width
        self.h = height
        # Mapa inicial: tudo VAZIO. As salas são "esculpidas" por scripts.
        self.cells = [[CellType.VOID for _ in range(width)] for _ in range(height)]

    # ------------------------------------------------------------ acesso ----
    def inside(self, pos):
        x, y = pos
        return 0 <= x < self.w and 0 <= y < self.h

    def at(self, pos):
        """Retorna o tipo da célula; fora do mapa = VOID (seguro p/ consultas)."""
        if not self.inside(pos):
            return CellType.VOID
        return self.cells[pos[1]][pos[0]]

    def is_walkable(self, pos):
        return self.at(pos) == CellType.FLOOR

    def set(self, pos, cell_type):
        if self.inside(pos):
            self.cells[pos[1]][pos[0]] = cell_type

    def rect_fill(self, x0, y0, x1, y1, cell_type):
        """Pinta um retângulo [x0..x1] x [y0..y1] inclusivo — usado pelos
        scripts de sala para esculpir chão/paredes rapidamente."""
        for yy in range(y0, y1 + 1):
            for xx in range(x0, x1 + 1):
                self.set((xx, yy), cell_type)

    def open_door(self, pos):
        """Transforma uma porta fechada em chão (porta aberta)."""
        self.set(pos, CellType.FLOOR)

    # -------------------------------------------------------- vizinhança ----
    # 8 direções: (dx, dy, orthogonal?)
    DIRS = [(1, 0, True), (-1, 0, True), (0, 1, True), (0, -1, True),
            (1, 1, False), (1, -1, False), (-1, 1, False), (-1, -1, False)]

    def neighbors(self, pos, walkable_only=True, blocked=None):
        """Vizinhos válidos de `pos`.
        blocked: conjunto de células ocupadas por ENTIDADES (entidades também
        bloqueiam passagem). Diagonal não corta quina de parede."""
        out = []
        x, y = pos
        for dx, dy, ortho in self.DIRS:
            nx, ny = x + dx, y + dy
            npos = (nx, ny)
            if walkable_only and not self.is_walkable(npos):
                continue
            if not walkable_only and not self.inside(npos):
                continue
            if not ortho:
                # anti-"corner cutting": as duas células ao lado da diagonal
                # precisam ser livres para ela ser utilizável
                if not self.is_walkable((x + dx, y)) or not self.is_walkable((x, y + dy)):
                    continue
            if blocked and npos in blocked:
                continue
            out.append(npos)
        return out

    # ------------------------------------------------------- distâncias -----
    @staticmethod
    def chebyshev(a, b):
        """Distância em nº de passos de 'rei do xadrez' (diagonal = 1 passo).
        É a métrica correta aqui porque 1 passo diagonal também custa 1 ação."""
        return max(abs(a[0] - b[0]), abs(a[1] - b[1]))

    @staticmethod
    def manhattan_meters(steps_ortho, steps_diag):
        """Converte uma sequência de passos em metros de mundo real:
        1,5 m por passo reto + 1,0 m por passo diagonal."""
        return steps_ortho * METRICS_ORTHOGONAL + steps_diag * METRICS_DIAGONAL

    @staticmethod
    def path_length_meters(path):
        """Metros totais de um caminho (lista de células consecutivas)."""
        ortho = diag = 0
        for a, b in zip(path, path[1:]):
            if a[0] != b[0] and a[1] != b[1]:
                diag += 1
            else:
                ortho += 1
        return Grid.manhattan_meters(ortho, diag)

    # ------------------------------------------------- caminho (BFS) --------
    def path(self, start, goal, blocked=None):
        """Menor caminho (em nº de passos) de start até goal, célula a célula.
        Retorna [] se não houver rota. `blocked` = células ocupadas por outras
        entidades (o jogador NÃO pode parar em cima de um guarda).

        IMPORTANTE (fila de ações): quem chama consome o resultado UMA célula
        por vez. Assim, se algo mudar no meio do trajeto (o jogador entrou na
        visão de um inimigo, apareceu um obstáculo...), o resto da fila é
        simplesmente descartado/reavaliado — exatamente a regra pedida."""
        if start == goal:
            return [start]
        if not self.is_walkable(goal):
            return []
        prev = {start: None}
        q = deque([start])
        while q:
            cur = q.popleft()
            for nb in self.neighbors(cur, walkable_only=True, blocked=blocked):
                if nb in prev:
                    continue
                prev[nb] = cur
                if nb == goal:
                    # reconstrói a trilha de volta até start
                    trail = [nb]
                    while trail[-1] != start:
                        trail.append(prev[trail[-1]])
                    trail.reverse()
                    return trail
                q.append(nb)
        return []

    # ------------------------------------------------------ linha de visão --
    def line_of_sight(self, a, b):
        """True se há visão entre a e b (paredes/portas bloqueiam).
        Usa amostragem super-amostrada de Bresenham simples — suficiente e
        determinístico para o raio de visão da IA."""
        x0, y0 = a
        x1, y1 = b
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        x, y = x0, y0
        while (x, y) != (x1, y1):
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x += sx
            if e2 < dx:
                err += dx
                y += sy
            if (x, y) == (x1, y1):
                break  # destino visível mesmo "dentro" de parede? não: só checamos intermediárias
            c = self.at((x, y))
            if c in (CellType.WALL, CellType.DOOR):
                return False
        return True
