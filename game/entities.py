# -*- coding: utf-8 -*-
"""
game/entities.py
================================================================================
TODAS as coisas vivas/interativas do mundo: jogador, guardas (IA), o homem
mascarado da cinemática, e itens (chave, barra de ferro).

FILOSOFIA DE TURNO (o "x" do projeto):
    - Nada se move sozinho por tempo. Só existe movimento quando alguém AGE.
    - O GameMaster mantém uma FILA DE AÇÕES. Quando o jogador dá UM passo
      (1 célula), cada entidade inimiga com algo pendente executa UMA ação
      (um passo, ou um golpe) — 1:1, como pediu o briefing:
        "se o jogador andar 1 quadrado, a IA anda 1 quadrado também".
    - Se o jogador clicar num ponto a 6 células, o jogo NÃO teletransporta:
      ele enqueue 6 passos; antes de CADA passo dos inimigos, a IA reavalia
      a situação (visão, distância, alvo) e pode ABANDONAR o antigo plano
      (ex.: muda de 'patrulhar' para 'atacar o jogador').

Entidades têm:
    pos        -> célula atual (tuple int)
    anim_pos   -> posição em pixels suavizada p/ desenho (lerp)
    hp/max_hp  -> vida
    alive      -> booleano
    kind       -> 'player' | 'guard' | 'masked' | ...
================================================================================
"""

import random
from .grid import Grid


class Entity:
    """Base para qualquer coisa que ocupa UMA célula da grid."""

    def __init__(self, pos, kind, color, max_hp=0):
        self.pos = tuple(pos)          # célula "lógica" (fonte da verdade)
        self.anim_pos = None           # px suavizados (definido pelo renderer)
        self.kind = kind
        self.color = color
        self.max_hp = max_hp
        self.hp = max_hp
        self.alive = True
        self.radius = 14               # raio visual do "boneco", em px

    @property
    def dead(self):
        return not self.alive

    def damage(self, amount):
        """Aplica dano; mata em hp<=0. Retorna True se a entidade morreu agora."""
        self.hp -= amount
        if self.hp <= 0:
            self.hp = 0
            self.alive = False
            return True
        return False

    def face_towards(self, target_pos):
        """Direção (dx,dy) 'olhando' para target — usada só p/ desenhar o rosto."""
        dx = (target_pos[0] > self.pos[0]) - (target_pos[0] < self.pos[0])
        dy = (target_pos[1] > self.pos[1]) - (target_pos[1] < self.pos[1])
        return dx, dy


class Player(Entity):
    """O protagonista. Começa algemado dentro da cela (flag `shackled`)."""

    def __init__(self, pos):
        from .config import PLAYER_COLOR, PLAYER_MAX_HP
        super().__init__(pos, 'player', PLAYER_COLOR, PLAYER_MAX_HP)
        self.shackled = True       # algemas: sem armas, ataque fraco
        self.has_key = False       # chave da cela
        self.cell_opened = False   # porta da cela destrancada/aberta
        self.weapon = None         # None | 'iron_bar'
        self.steps_taken = 0.0     # odômetro em metros (flavor p/ HUD)

    # -- inventário -----------------------------------------------------------
    def pick_key(self):
        self.has_key = True

    def unlock_shackles(self):
        """Destravar as algemas exige a chave (regra da demo)."""
        if self.has_key:
            self.shackled = False
            return True
        return False

    def equip(self, weapon_id):
        self.weapon = weapon_id

    @property
    def can_attack(self):
        # Algemado ainda pode socar (dano fraco); com barra, bate muito mais.
        return self.alive

    def attack_damage(self):
        from .config import DAMAGE_BAREHANDS, DAMAGE_IRON_BAR
        dmg = DAMAGE_IRON_BAR if self.weapon == 'iron_bar' else DAMAGE_BAREHANDS
        return random.randint(dmg[0], dmg[1])


class Guard(Entity):
    """Inimigo com IA simples orientada a OBJETIVOS (state machine).

    Estados possíveis:
        PATROL -> segue uma fila de pontos (waypoints), 1 passo por tick de turno
        HUNT   -> viu o jogador; perseguindo (recalcula rota a cada passo)
        ATTACK -> jogador ao alcance; golpa em vez de andar

    A reavaliação acontece ANTES de cada ação individual (método think()),
    exatamente como pedido: 'antes das entidades fazerem sua ação elas tem que
    analisar a situacao uma vez'.
    """

    def __init__(self, pos, waypoints=None):
        from .config import GUARD_COLOR, GUARD_MAX_HP, AI_DETECT_RANGE
        super().__init__(pos, 'guard', GUARD_COLOR, GUARD_MAX_HP)
        self.waypoints = list(waypoints or [])   # fila de patrulha (células)
        self.wp_index = 0
        self.state = 'PATROL'
        self.path_queue = []                     # fila de passos p/ destino atual
        self.detect_range = AI_DETECT_RANGE
        self.alert_message = None                # p/ log narrativo ("Guarda te viu!")

    # --------------------------------------------------------- percepção ----
    def can_see_player(self, gm):
        """Visão = raio Chebyshev + linha de visão livre (paredes bloqueiam)."""
        p = gm.player
        if not p.alive:
            return False
        if Grid.chebyshev(self.pos, p.pos) > self.detect_range:
            return False
        return gm.grid.line_of_sight(self.pos, p.pos)

    # ------------------------------------------------------- decisão --------
    def think(self, gm):
        """Reavalia prioridades. Chamado PELO GAME MASTER imediatamente antes
        desta guarda agir. Pode trocar de estado e invalidar planos antigos."""
        if self.can_see_player(gm):
            was_hunting = self.state in ('HUNT', 'ATTACK')
            self.state = ('ATTACK'
                          if Grid.chebyshev(self.pos, gm.player.pos) <= gm.attack_range
                          else 'HUNT')
            if not was_hunting:
                self.alert_message = "Um guarda percebeu você!"
            # Alvo mudou => descarta a rota antiga de patrulha.
            self.path_queue = []
        elif self.state in ('HUNT', 'ATTACK'):
            # Perdeu o jogador de vista: volta a patrulhar o último waypoint.
            self.state = 'PATROL'
            self.path_queue = []

    def act(self, gm):
        """Executa UMA ação atômica (1 passo OU 1 golpe). Retorna texto de log."""
        self.think(gm)
        if self.alert_message:
            msg = self.alert_message
            self.alert_message = None
            return msg

        if self.state == 'ATTACK':
            return self._attack(gm)
        if self.state == 'HUNT':
            return self._hunt_step(gm)
        return self._patrol_step(gm)

    # --------------------------------------------------------- ações --------
    def _attack(self, gm):
        from .config import DAMAGE_GUARD
        dmg = random.randint(*DAMAGE_GUARD)
        died = gm.player.damage(dmg)
        gm.add_float(self.pos, f"-{dmg}", red=True)
        if died:
            gm.on_player_death("Um guarda deu o golpe final.")
        return f"O guarda golpeia você! (-{dmg} HP)"

    def _hunt_step(self, gm):
        """Perseguição: recalcula BFS até o jogador quando a fila esvazia.
        Como recalcular a cada passo garante reação viva ao movimento do
        jogador (fila 1:1 entre os lados)."""
        if not self.path_queue:
            blocked = gm.occupied_cells(exclude=self)
            route = gm.grid.path(self.pos, gm.player.pos, blocked=blocked)
            self.path_queue = route[1:] if len(route) > 1 else []
        if self.path_queue:
            nxt = self.path_queue.pop(0)
            gm.move_entity(self, nxt)
            return "O guarda avança na sua direção."
        return "O guarda tenta avançar, mas está bloqueado."

    def _patrol_step(self, gm):
        """Patrulha: persegue a fila de waypoints andando 1 célula por ação.
        Exemplo do briefing: 'ela tem que ir pro quadrado X, está em Z, são 10
        quadrados; quando o jogador anda 1, ela anda 1, faltam 9...' — é
        exatamente esta fila (`path_queue`) consumida aos poucos."""
        if not self.waypoints:
            return None
        target = self.waypoints[self.wp_index]
        if self.pos == target:
            self.wp_index = (self.wp_index + 1) % len(self.waypoints)
            target = self.waypoints[self.wp_index]
        if not self.path_queue:
            blocked = gm.occupied_cells(exclude=self)
            route = gm.grid.path(self.pos, target, blocked=blocked)
            self.path_queue = route[1:] if len(route) > 1 else []
        if self.path_queue:
            nxt = self.path_queue.pop(0)
            gm.move_entity(self, nxt)
        return None


class MaskedMan(Entity):
    """Apenas figurante da CINEMÁTICA inicial: aparece, atira a chave, sai.
    Não tem IA de combate; seus 'passos' são roteirizados pelo script."""

    def __init__(self, pos):
        from .config import MASKED_COLOR
        super().__init__(pos, 'masked', MASKED_COLOR, 0)
        self.leaving = False
