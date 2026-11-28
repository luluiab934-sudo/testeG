# -*- coding: utf-8 -*-
"""
game/cutscene.py
================================================================================
Sistema de CINEMÁTICAS in-engine (dentro do jogo, na mesma grid!).

Como funciona:
    Um "script" é uma lista de linhas:  (duração_seg, texto, callback_ou_None)
    - O GameMaster chama update(dt) todo frame.
    - Cada linha avança no tempo OU com clique do mouse.
    - Callbacks fazem o mundo reagir EM TEMPO REAL na grid: o homem mascarado
      anda célula a célula, a chave quica pelo chão, a porta muda de estado...
      Ou seja: a cinemática NÃO é um vídeo — é o próprio simulador de grid
      rodando sob controle do roteiro. (Isso mantém o motor coeso p/ o futuro.)

A cena de abertura ("O Despertar"):
    Cela -> algemas -> chave atirada -> homem mascarado vai embora.
================================================================================
"""


class Cutscene:
    def __init__(self, lines):
        """lines: lista de (duracao, texto, callback)."""
        self.lines = lines
        self.index = 0            # linha atual
        self.timer = 0.0          # segundos decorridos na linha atual
        self.finished = False
        self._started = False     # dispara o callback da linha 1x só

    @property
    def current(self):
        if self.index < len(self.lines):
            return self.lines[self.index]
        return None

    def advance(self):
        """Passa para a próxima linha; marca finished ao final."""
        self.index += 1
        self.timer = 0.0
        self._started = False
        if self.index >= len(self.lines):
            self.finished = True

    def update(self, dt, gm):
        """Avança o relógio da linha atual; chama o callback uma vez no início
        da linha e auto-avança quando a duração expira."""
        line = self.current
        if line is None:
            self.finished = True
            return
        dur, _text, cb = line
        if not self._started:
            self._started = True
            if cb:
                cb(gm)               # o roteiro manipula o MUNDO real aqui
        self.timer += dt
        if self.timer >= dur:
            self.advance()

    def click(self, gm):
        """Clique do usuário acelera a cena (pula para a próxima linha)."""
        # Garante que o callback da linha atual já rodou antes de pular:
        line = self.current
        if line and not self._started:
            self._started = True
            if line[2]:
                line[2](gm)
        self.advance()


def opening_cutscene():
    """Roteiro da abertura. Os callbacks são closures criados por
    build_opening_scene() no game_master (precisam do contexto do mundo).

    Formato: (segundos_de_exibicao, legenda, identificador_do_beat)
    O identificador é resolvido p/ função pelo GameMaster — assim este módulo
    fica livre de dependências circulares."""
    beats = [
        (3.2, "Você acorda no escuro. Gelo no chão. Metal nos pulsos.", 'wake'),
        (3.4, "Uma cela. Você não sabe há quanto tempo está aqui.", 'look_cell'),
        (3.6, "Passos se aproximam do outro lado do corredor...", 'masked_appears'),
        (3.2, "Um HOMEM MASKARADO surge diante da grade.", 'masked_reach'),
        (3.4, "Ele atira algo pequeno e metálico para dentro da cela.", 'throw_key'),
        (3.2, "Sem dizer uma palavra, ele se vai.", 'masked_leaves'),
        (3.6, "Uma chave. Algemas. Uma porta. Use o MOUSE para agir.", 'end'),
    ]
    return Cutscene(beats)
