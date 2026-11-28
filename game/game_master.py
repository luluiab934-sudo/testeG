# -*- coding: utf-8 -*-
"""
game/game_master.py
================================================================================
O GAME MASTER — toda a lógica do jogo mora aqui (sem pygame de desenho, sem
input direto). É um "simulador de turno" puro, o que facilita testes e a
expansão futura (salvar/recarregar, multi-sala, novos inimigos...).

====================  AS REGRAS DE TURNO (implementadas aqui)  ================

1) O MUNDO SÓ ANDA QUEM AGE (turno por fila de ações):
   Quando NÃO há combate declarado, ninguém se move "por relógio". O mundo é
   congelado entre turnos. Quando o jogador age (anda/interage), TODAS as
   entidades que têm algo pendente executam UMA ação cada — em FILA:
       passo do jogador  ->  guarda A age  ->  guarda B age  ->  próximo passo
   Isso é literalmente o "andar de forma igual": 1 quadrado para cada lado.

2) CLIQUE LONGE = VÁRIOS PASSOS COMPUTADOS UM DE CADA VEZ:
   Clicar numa célula a 6 passos enqueueia uma fila de 6 micro-ações do
   jogador. Entre cada micro-ação, os inimigos agem 1x. Nada de "pular".

3) REAVALIAÇÃO ANTES DE CADA AÇÃO DA IA ("think before act"):
   Guard.think() roda imediatamente antes de cada ação da guarda. Se a
   situação mudou (jogador entrou no campo de visão / saiu dele), o plano
   antigo é DESCARTADO (path_queue limpada) e um novo objetivo assume.
   Exemplo do briefing: a IA ia para X; vê o jogador perto do alvo; para e
   passa a ATACAR em vez de continuar a rota.

4) COMBATE:
   - Fora do alcance: clique azul = mover.
   - Inimigo adjacente (inclui diagonal): ele aparece destacado em VERMELHO;
     clicar nele gasta sua ação em um golpe (dano depende da arma).
   - Combate é INEVITÁVEL na demo: os dois guardas patrulham o corredor e,
     ao te verem, perseguem até matar ou morrer.

5) CINEMÁTICA = ROTEIRO SOBRE O MESMO SIMULADOR:
   As cutscenes usam o mesmo grid/movimento (closures registrados abaixo).
================================================================================
"""

from collections import deque
import heapq

from .grid import Grid, CellType
from .entities import Player, Guard, MaskedMan
from .items import build_items
from .cutscene import opening_cutscene
from .config import (ATTACK_RANGE, GRID_STEP_SECONDS, DOOR, DOOR_OPEN,
                     PLAYER_MAX_HP)


class GameMaster:
    def __init__(self):
        # ---------------------------------------------------------- MAPA ----
        # Layout da DEMO (20x12 células):
        #   Cela do jogador (trancada) à esquerda; corredor à direita com
        #   dois guardas jogando dados; barra de ferro largada no chão.
        self.grid = Grid(20, 12)
        self.CELL_X0, self.CELL_X1 = 3, 8          # interior da cela
        self.CELL_Y0, self.CELL_Y1 = 2, 7
        self.DOOR_CELL = (8, 5)                    # porta da cela
        self._build_map()

        # ------------------------------------------------------ ENTIDADES ---
        self.player = Player((5, 4))               # algemado, dentro da cela
        self.masked = None                         # surge só na cinemática
        self.guards = [
            # Guarda 1: patrulha o corredor inteiro (fila de waypoints).
            Guard((11, 5), waypoints=[(11, 5), (16, 5), (16, 7), (11, 7)]),
            # Guarda 2: anda só entre duas células — "cada um em um ponto".
            Guard((13, 6), waypoints=[(13, 6), (14, 7)]),
        ]
        self.enemies = list(self.guards)           # alias p/ renderer/IA
        self.items = build_items()                 # chave + barra de ferro

        # ------------------------------------------------- MÁQUINA DE ESTADOS
        # FASES: 'cutscene' -> 'play' -> 'victory' | 'defeat'
        self.phase = 'cutscene'
        self.cutscene = opening_cutscene()         # roteiro da abertura
        self.beat_handlers = self._register_beats()  # id -> closure de mundo
        self._hook_cutscene_callbacks()            # liga beats -> closures já!

        # -------------------------------------------------- FILA DE AÇÕES ---
        # Cada elemento é ('player_step', célula) | ('enemy_tick', None).
        # O jogador planeja N passos; inserimos um enemy_tick ENTRE cada par
        # de passos => 1:1 garantido por construção.
        self.action_queue = deque()

        # FILA PRIORITÁRIA da coreografia (min-heap por tempo). Só a CINEMÁTICA
        # usa; o combate é 100% dirigido pela fila de turnos acima.
        self.scheduled = []

        # --------------------------------------------------- ANIMAÇÃO -------
        # Motor de animação UMA-CÉLULA-POR-VEZ: enquanto um passo anima, a
        # fila inteira espera. Assim o jogo "computa cada quadrado de uma vez"
        # e as entidades reagem entre os passos (nunca em salto).
        #   pending_pos : destino lógico já assumido pela entidade
        #   prev_pos    : célula de origem do passo atual (interpolamos px)
        self.animating = False
        self.anim_entity = None
        self.pending_pos = {}       # id(entity) -> célula destino
        self.prev_pos = {}          # id(entity) -> célula de origem
        self.anim_t = 0.0           # relógio do passo em curso (só p/ pixels)
        self.anim_cb = None                        # callback ao terminar
        self.step_seconds = GRID_STEP_SECONDS
        self._cutscene_timer = 0.0                 # relógio p/ coreografia

        # ------------------------------------------------------- NARRAÇÃO ---
        self.log_lines = []                        # últimas ~5 mensagens
        self.floats = []                           # números de dano flutuantes
        self.objective = ""                        # texto-objetivo do HUD
        self.meters_walked = 0.0                   # odômetro flavor
        self.combat_started = False                # combate declarado?
        self.turn_count = 0                        # nº de micro-turnos resolvidos

        self._set_objective("Observe a cena...")

    # ============================================================== MAPA ====
    def _build_map(self):
        g = self.grid
        # Paredes externas da cela (com 1 célula de folga p/ grade visual)
        g.rect_fill(self.CELL_X0 - 1, self.CELL_Y0 - 1,
                    self.CELL_X1 + 1, self.CELL_Y1 + 1, CellType.WALL)
        g.rect_fill(self.CELL_X0, self.CELL_Y0, self.CELL_X1, self.CELL_Y1,
                    CellType.FLOOR)
        g.set(self.DOOR_CELL, CellType.DOOR)       # porta trancada
        # Corredor/sala dos guardas
        g.rect_fill(9, 4, 19, 8, CellType.FLOOR)
        for x in range(9, 20):
            for y in (3, 9):
                g.set((x, y), CellType.WALL)
        for y in range(4, 9):
            g.set((19, y), CellType.WALL)

    # ==================================================== BEATS DE ROTEIRO ===
    def _register_beats(self):
        """Cada 'beat' da cinemática vira uma função que mexe no MUNDO real.
        Assim a cutscene não é um filme: é o simulador sob roteiro."""

        def wake(gm):
            gm.log("Seus pulsos estão algemados à parede.")

        def look_cell(gm):
            gm.log("A cela é estreita. A porta está TRANCADA por fora.")

        def masked_appears(gm):
            # Ele nasce do lado de fora, no fim do corredor, e caminha até a porta.
            gm.masked = MaskedMan((17, 5))
            gm.masked_path = [(16, 5), (15, 5), (14, 5), (13, 5), (12, 5), (11, 5), (10, 5)]
            gm._choreograph_masked()

        def masked_reach(gm):
            gm.log("Ele para diante da grade e o observa em silêncio.")

        def throw_key(gm):
            # A chave "voa" quicando célula a célula até parar em (13,4).
            gm.key_bounce = [(10, 5), (11, 5), (12, 4), (13, 4)]
            gm._choreograph_key()

        def masked_leaves(gm):
            if gm.masked:
                gm.masked.leaving = True
                gm.masked_path = [(12, 5), (14, 5), (16, 5), (18, 5)]
                gm._choreograph_masked()

        def end(gm):
            gm.log("Use o MOUSE: clique nos quadrados azuis para andar, "
                   "nos itens para interagir, nos inimigos vermelhos para atacar.")

        return {'wake': wake, 'look_cell': look_cell,
                'masked_appears': masked_appears, 'masked_reach': masked_reach,
                'throw_key': throw_key, 'masked_leaves': masked_leaves,
                'end': end}

    # ---------------------------------------------------------- core --------
    def start(self):
        """Chamado pelo main() uma única vez: liga os beats do roteiro às
        closures de mundo e dispara a cinemática."""
        self._hook_cutscene_callbacks()

    def _hook_cutscene_callbacks(self):
        """Liga os ids do roteiro às funções registradas."""
        new_lines = []
        for dur, text, beat_id in self.cutscene.lines:
            cb = self.beat_handlers.get(beat_id)
            new_lines.append((dur, text, cb))
        self.cutscene.lines = new_lines

    def _schedule(self, delay, fn):
        """Agenda fn para depois de `delay` segundos de tempo REAL.
        Usado só pela COREOGRAFIA da cinemática (o roteiro roda em tempo
        real; o TURNO dos combates continua strictamente em fila)."""
        heapq.heappush(self.scheduled, (self._cutscene_timer + delay, len(self.scheduled), fn))

    def _run_scheduled(self):
        while self.scheduled and self.scheduled[0][0] <= self._cutscene_timer:
            _, _, fn = heapq.heappop(self.scheduled)
            fn()

    def _choreograph_masked(self):
        """Move o homem mascarado pela fila `masked_path`, 1 célula por vez,
        SEM consumir o turno do jogador (é roteiro, não combate)."""
        def step():
            if not self.masked or not getattr(self, 'masked_path', []):
                return
            nxt = self.masked_path.pop(0)
            self.move_entity(self.masked, nxt)
            self._schedule(self.step_seconds * 1.25, step)
        step()

    def _choreograph_key(self):
        """A chave quica: reaparece em cada célula da fila com pequeno atraso
        e finalmente POUSA (fica visível/coletável) na última delas."""
        def hop():
            if not getattr(self, 'key_bounce', []):
                return
            cell = self.key_bounce.pop(0)
            key_item = next(i for i in self.items if i.id == 'key')
            key_item.pos = cell
            key_item.hidden = len(self.key_bounce) > 0   # só pousa no fim
            self.add_float(cell, "*", red=False)          # faísca do metal
            self._schedule(0.16, hop)
        hop()

    # ================================================================== IA ==
    @property
    def attack_range(self):
        return ATTACK_RANGE

    def occupied_cells(self, exclude=None):
        """Células bloqueadas por entidades vivas (para pathfinding)."""
        out = set()
        ents = [self.player] + self.enemies + ([self.masked] if self.masked else [])
        for e in ents:
            if e is exclude or not e.alive:
                continue
            out.add(e.pos)
        return out

    def enemies_acting(self):
        """Inimigos vivos que devem responder ao turno do jogador."""
        return [g for g in self.enemies if g.alive]

    # --------------------------------------------------------- movimento ----
    def move_entity(self, entity, cell):
        """Move uma entidade EXATAMENTE 1 célula e inicia a animação do passo.

        Este é o único jeito do mundo mudar de lugar: sempre célula a célula.
        `prev_pos` guarda a origem para o renderer interpolar (lerp) os pixels;
        assim o jogador VÊ cada quadrado sendo atravessado, nunca um salto."""
        from .grid import METRICS_ORTHOGONAL, METRICS_DIAGONAL
        assert Grid.chebyshev(entity.pos, cell) == 1, "passo deve ser de 1 célula"
        ortho = (entity.pos[0] == cell[0]) or (entity.pos[1] == cell[1])
        if entity is self.player:
            self.meters_walked += METRICS_ORTHOGONAL if ortho else METRICS_DIAGONAL
        self.prev_pos[id(entity)] = entity.pos
        entity.pos = cell
        self.animating = True
        self.anim_entity = entity
        self.anim_t = 0.0

    def update(self, dt):
        """Chamado todo frame pelo loop principal.

        ATENÇÃO (regra de ouro do design): aqui o relógio serve APENAS para
        suavizar ANIMAÇÃO. Nenhuma lógica de turno roda 'por tempo' — quando o
        jogador não age, nenhuma entidade se move. O único uso de timer real é
        a coreografia da cinemática de abertura."""
        self._cutscene_timer += dt
        # --- agenda da cinemática (só passos de roteiro) ---------------------
        if self.phase == 'cutscene':
            self._run_scheduled()
        # --- fim da animação do passo atual -----------------------------------
        if self.animating:
            self.anim_t += dt
            if self.anim_t >= self.step_seconds:
                self.animating = False
                self.anim_entity = None
        # --- cinemática --------------------------------------------------------
        if self.phase == 'cutscene':
            self.cutscene.update(dt, self)
            if self.cutscene.finished:
                self.phase = 'play'
                self._refresh_objective()
            self._tick_floats(dt)
            return
        # --- fila de ações do turno (consome UMA micro-ação por vez) -----------
        if not self.animating and self.action_queue:
            kind, payload = self.action_queue.popleft()
            if kind == 'player_step':
                self._do_player_step(payload)
            elif kind == 'enemy_tick':
                self._do_enemy_ticks()
        self._check_victory_or_defeat()
        self._tick_floats(dt)

    def _tick_floats(self, dt):
        for f in self.floats:
            f['t'] += dt
        self.floats = [f for f in self.floats if f['t'] < 1.0]

    # -------------------------------------------------- resolução de turno --
    def _do_player_step(self, cell):
        """UM passo do jogador (1 célula). A fila já garante que, logo depois
        deste passo, virá um 'enemy_tick' — o 1:1 do briefing.

        REGRA DE REAVALIAÇÃO CONTÍNUA: se a situação mudou desde que o clique
        foi dado (ex.: um guarda entrou em ataque e agora BLOQUEIA a rota), o
        resto da fila antiga é descartada e o destino é replanejado. É o
        espelho da regra da IA aplicada ao lado do jogador."""
        if cell in self.occupied_cells(exclude=self.player):
            self.action_queue.clear()
            route = self.grid.path(self.player.pos, cell,
                                   blocked=self.occupied_cells(exclude=self.player))
            for c in route[1:]:
                self.action_queue.append(('player_step', c))
                self.action_queue.append(('enemy_tick', None))
            return
        self.move_entity(self.player, cell)
        self.turn_count += 1
        # coleta automática ao pisar em item visível
        for it in self.items:
            if not getattr(it, 'hidden', False):
                it.try_pickup(self, self.player)
        self._refresh_objective()

    def _do_enemy_ticks(self):
        """Cada entidade inimiga executa UMA ação (pensando antes)."""
        for g in self.enemies_acting():
            if not g.alive:
                continue
            msg = g.act(self)
            if msg:
                self.log(msg)

    # ------------------------------------------------------- interação ------
    def enqueue_player_path(self, target):
        """Planeja o caminho até `target` e enqueueia passo-a-passo com um
        enemy_tick INTERCALADO (regra 1:1 do briefing)."""
        blocked = self.occupied_cells(exclude=self.player)
        route = self.grid.path(self.player.pos, target, blocked=blocked)
        if len(route) < 2:
            return False
        for cell in route[1:]:
            self.action_queue.append(('player_step', cell))
            self.action_queue.append(('enemy_tick', None))
        return True

    def player_attack(self, guard):
        """Gasta a ação do jogador num golpe; depois cada outro inimigo age."""
        if self.animating or self.phase != 'play':
            return
        dmg = self.player.attack_damage()
        died = guard.damage(dmg)
        self.add_float(guard.pos, f"-{dmg}", red=True)
        weapon = "barra de ferro" if self.player.weapon == 'iron_bar' else "punho"
        self.log(f"Você acerta o guarda com a {weapon}! (-{dmg} HP)")
        if died:
            self.log("Um guarda cai no chão. Silêncio por um instante.")
        self.turn_count += 1
        self.action_queue.append(('enemy_tick', None))

    def try_interact_at(self, cell):
        """Cliques em alvos especiais: porta da cela, algemas, itens.
        Retorna True se o clique foi consumido por uma interação."""
        p = self.player
        # Porta da cela: precisa estar ADJACENTE + ter a chave
        if cell == self.DOOR_CELL:
            if self.grid.at(cell) == CellType.DOOR:
                if p.has_key and Grid.chebyshev(p.pos, cell) <= 1:
                    self.grid.open_door(cell)
                    p.cell_opened = True
                    self.log("A fechadura cede. A porta da cela range aberta.")
                    self._refresh_objective()
                elif not p.has_key:
                    self.log("Trancado. Você precisa de uma chave.")
                else:
                    self.log("Chegue mais perto da porta.")
                return True
            # porta já aberta => cai no movimento normal (andar até/através)
        # Algemas: clicáveis quando adjacentes à parede/pulso OU sobre si
        if cell == p.pos and p.shackled:
            if p.has_key:
                p.unlock_shackles()
                self.log("As algemas caem. Seus pulsos finalmente livres!")
                self._refresh_objective()
            else:
                self.log("Algemas presas. Sem a chave você não sai delas.")
            return True
        # Itens no chão: andar até lá (coleta automática no passo)
        for it in self.items:
            if not it.taken and it.pos == cell and not getattr(it, 'hidden', False):
                return self.enqueue_player_path(cell)
        return False

    # ------------------------------------------------------------ helpers ---
    def reachable_cells(self):
        """Células alcançáveis AGORA (destinos válidos p/ highlight azul).

        O flood-fill PARA numa célula ocupada por entidade viva: você pode
        andar até o lado de um guarda, mas não através/de cima dele. É isso
        que faz a posição dos inimigos importar taticamente na grid."""
        start = self.player.pos
        blocked = self.occupied_cells(exclude=self.player)
        seen, stack = {start}, [start]
        frontier = set()
        while stack:
            cur = stack.pop()
            for nb in self.grid.neighbors(cur, walkable_only=True):
                if nb in seen:
                    continue
                seen.add(nb)
                if nb in blocked:
                    frontier.add(nb)   # alvo "encostado": mostra, não atravessa
                else:
                    stack.append(nb)
        return (seen | frontier) - {start}

    def targets_in_range(self):
        """Inimigos vivos adjacentes ao jogador (ícone vermelho p/ ataque)."""
        return [g for g in self.enemies
                if g.alive and Grid.chebyshev(g.pos, self.player.pos) <= ATTACK_RANGE]

    def add_float(self, cell, text, red):
        self.floats.append({'cell': cell, 'text': text, 'red': red, 't': 0.0})

    def log(self, text):
        self.log_lines.append(text)
        if len(self.log_lines) > 5:
            self.log_lines.pop(0)

    def _set_objective(self, text):
        self.objective = text

    def _refresh_objective(self):
        p = self.player
        if not p.cell_opened and not p.has_key:
            self._set_objective("Pegue a CHAVE atirada na cela")
        elif p.shackled:
            self._set_objective("Destrave as ALGEMAS (clique em você)")
        elif not p.cell_opened:
            self._set_objective("Abra a PORTA da cela (clique nela)")
        elif any(g.alive for g in self.guards):
            if not self.combat_started:
                self.combat_started = True
                self.log("Você está no corredor. Os guardas vão reagir — "
                         "não há como evitar o confronto.")
            bar = next((i for i in self.items if i.id == 'iron_bar'), None)
            if bar and not bar.taken:
                self._set_objective("Pegue a BARRA DE FERRO e derrube os guardas")
            else:
                self._set_objective("Derrube os dois guardas")

    def on_player_death(self, reason):
        self.phase = 'defeat'
        self.log(reason)

    def _check_victory_or_defeat(self):
        """Condições de fim de demo. Roda após cada micro-ação resolvida."""
        if self.phase != 'play':
            return
        if not self.player.alive:
            self.phase = 'defeat'
            self.log("Você caiu no corredor. Fim da demo.")
            return
        if all(not g.alive for g in self.guards):
            self.phase = 'victory'
            self.log("Os dois guardas não se levantam. Por ora, o jogo acaba aqui.")

    # ------------------------------------------------- entrada (mouse) ------
    def handle_click(self, cell):
        """Traduz um clique do mouse em INTENÇÃO, conforme a fase."""
        if self.phase == 'cutscene':
            self.cutscene.click(self)   # clique acelera a cena
            return
        if self.phase != 'play':
            return
        if self.animating:
            return                      # fila ocupada: ignora (evita corrida)
        # 1) Clique num inimigo ao alcance => ATACAR
        for g in self.targets_in_range():
            if g.pos == cell:
                self.player_attack(g)
                return
        # 2) Interações especiais (porta, algemas, item)
        if self.try_interact_at(cell):
            return
        # 3) Movimento planejado (vira fila de passos 1:1 com os inimigos)
        if cell in self.reachable_cells():
            self.enqueue_player_path(cell)

    def restart(self):
        """Reinicia a demo (após vitória/derrota)."""
        self.__init__()
