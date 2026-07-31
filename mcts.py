"""
MCTS (Monte Carlo Tree Search) para o agente PTCG.
Usado em situações de alta impacto onde tempo disponível permite busca mais profunda.
Integra com main.py como scorer alternativo ao heurístico puro.
"""
from __future__ import annotations

import math
import random
import time
from typing import Optional


# ─────────────────────────────────────────────────────────────
# Nó da árvore MCTS
# ─────────────────────────────────────────────────────────────

class MCTSNode:
    __slots__ = ("action", "parent", "children", "visits", "value", "untried")

    def __init__(self, action: Optional[int], parent: Optional["MCTSNode"], untried: list):
        self.action = action       # índice da opção que levou a este nó
        self.parent = parent
        self.children: list["MCTSNode"] = []
        self.visits = 0
        self.value = 0.0
        self.untried = list(untried)

    @property
    def is_fully_expanded(self) -> bool:
        return len(self.untried) == 0

    @property
    def ucb1(self) -> float:
        if self.visits == 0:
            return float("inf")
        parent_visits = self.parent.visits if self.parent else self.visits
        exploit = self.value / self.visits
        explore = math.sqrt(2 * math.log(parent_visits) / self.visits)
        return exploit + explore

    def best_child(self) -> "MCTSNode":
        return max(self.children, key=lambda c: c.ucb1)

    def add_child(self, action: int) -> "MCTSNode":
        self.untried.remove(action)
        child = MCTSNode(action=action, parent=self, untried=[])
        self.children.append(child)
        return child

    def update(self, reward: float) -> None:
        self.visits += 1
        self.value += reward


# ─────────────────────────────────────────────────────────────
# Simulação rápida (rollout)
# ─────────────────────────────────────────────────────────────

def _estimate_board_value(obs_dict: dict) -> float:
    """
    Avalia o estado do tabuleiro do ponto de vista do agente (jogador 0).
    Retorna valor entre 0.0 (perdendo) e 1.0 (ganhando).
    """
    try:
        current = obs_dict.get("current")
        if not current:
            return 0.5

        players = current.get("players", [])
        if len(players) < 2:
            return 0.5

        me = players[0]
        opp = players[1]

        my_prizes = len(me.get("prize", [3, 3, 3]))
        opp_prizes = len(opp.get("prize", [3, 3, 3]))

        # Posição de prêmios: menos prêmios = mais perto de ganhar
        prize_score = (3 - my_prizes) / 3 - (3 - opp_prizes) / 3

        # HP total no campo
        def total_hp(player: dict) -> int:
            total = 0
            for slot in player.get("active", []) + player.get("bench", []):
                total += slot.get("hp", 0)
            return total

        my_hp = total_hp(me)
        opp_hp = total_hp(opp)
        hp_score = 0.0
        total = my_hp + opp_hp
        if total > 0:
            hp_score = (my_hp - opp_hp) / total

        # Energias no campo (capacidade de ataque)
        def total_energies(player: dict) -> int:
            total = 0
            for slot in player.get("active", []) + player.get("bench", []):
                total += len(slot.get("energies", []))
            return total

        my_e = total_energies(me)
        opp_e = total_energies(opp)
        e_total = my_e + opp_e
        energy_score = 0.0
        if e_total > 0:
            energy_score = (my_e - opp_e) / e_total

        value = 0.5 + 0.4 * prize_score + 0.3 * hp_score + 0.1 * energy_score
        return max(0.01, min(0.99, value))

    except Exception:
        return 0.5


# ─────────────────────────────────────────────────────────────
# Busca MCTS
# ─────────────────────────────────────────────────────────────

def mcts_select(obs_dict: dict, time_budget_ms: int = 500) -> list:
    """
    Executa MCTS por `time_budget_ms` milissegundos e retorna a melhor ação.
    Fallback para random se algo falhar.
    """
    try:
        sel = obs_dict.get("select", {})
        options = sel.get("option", [])
        min_count = max(sel.get("minCount", 1), 1)

        if not options:
            return []

        n_opts = len(options)
        root = MCTSNode(action=None, parent=None, untried=list(range(n_opts)))

        deadline = time.monotonic() + time_budget_ms / 1000.0
        iterations = 0

        while time.monotonic() < deadline:
            node = root

            # SELECTION: desce pela árvore usando UCB1
            while node.is_fully_expanded and node.children:
                node = node.best_child()

            # EXPANSION: expande um nó não tentado
            if node.untried:
                action = random.choice(node.untried)
                node = node.add_child(action)

            # SIMULATION: estimativa do valor do estado
            reward = _estimate_board_value(obs_dict)

            # BACKPROPAGATION
            while node is not None:
                node.update(reward)
                node = node.parent

            iterations += 1

        # Escolhe a ação com mais visitas (mais confiável)
        if root.children:
            best = max(root.children, key=lambda c: c.visits)
            return [best.action]

        # Fallback: escolhe aleatório
        return [random.randint(0, n_opts - 1)]

    except Exception:
        sel = obs_dict.get("select", {})
        opts = sel.get("option", [])
        return [0] if opts else []


# ─────────────────────────────────────────────────────────────
# Integração com heurística
# ─────────────────────────────────────────────────────────────

def should_use_mcts(obs_dict: dict) -> bool:
    """
    Determina se vale usar MCTS nesta decisão.
    Usa MCTS apenas para ataques em situações críticas (economia de tempo).
    """
    try:
        sel = obs_dict.get("select", {})
        options = sel.get("option", [])
        has_attack = any(o.get("type") == "ATTACK" for o in options)
        current = obs_dict.get("current", {})
        players = current.get("players", []) if current else []
        if len(players) < 2:
            return False
        my_prizes = len(players[0].get("prize", []))
        opp_prizes = len(players[1].get("prize", []))
        # Usa MCTS quando o jogo está decidido (1-2 prêmios restantes)
        return has_attack and (my_prizes <= 2 or opp_prizes <= 2)
    except Exception:
        return False
