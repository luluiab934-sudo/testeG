# -*- coding: utf-8 -*-
"""
game/items.py
================================================================================
Itens do mundo. Também vivem na GRID: cada item ocupa exatamente uma célula.

Regra de coleta da demo: o jogador COLETA ao PASSAR pela célula do item
(nada de inventário complexo por enquanto — simplificar hoje para expandir
amanhã; a estrutura já prevê `on_pickup` custom por tipo).

Tipos:
    key       -> chave atirada pelo homem mascarado (abre a cela)
    iron_bar  -> barra de ferro no corredor (vira arma ao coletar)
================================================================================
"""


class Item:
    def __init__(self, item_id, pos, label):
        self.id = item_id          # identificador estável p/ scripts/save
        self.pos = tuple(pos)      # célula onde o item repousa
        self.label = label         # nome bonito p/ log ("Chave da cela")
        self.taken = False
        self.hidden = False        # True durante o "quicar" da cinemática

    def try_pickup(self, gm, entity):
        """Se `entity` estiver em cima do item, coleta. Retorna True se pegou.
        Itens ainda 'hidden' (quicando na cinemática) não podem ser coletados."""
        if self.taken or self.hidden or entity.pos != self.pos:
            return False
        self.taken = True
        # Comportamento específico por tipo de item:
        if self.id == 'key':
            entity.pick_key()
            gm.log("Você pega a CHAVE. Ela é pequena, mas vale a liberdade.")
        elif self.id == 'iron_bar':
            entity.equip('iron_bar')
            gm.log("Você empunha a BARRA DE FERRO. Agora seus golpes doem de verdade.")
        else:
            gm.log(f"Você pegou: {self.label}")
        return True


def build_items():
    """Fábrica dos itens da DEMO. No futuro, isso virá de arquivos JSON/mapa."""
    from .config import KEY_COLOR, BAR_COLOR
    key = Item('key', (13, 4), "Chave da cela")
    key.color = KEY_COLOR
    bar = Item('iron_bar', (17, 6), "Barra de ferro")
    bar.color = BAR_COLOR
    return [key, bar]
