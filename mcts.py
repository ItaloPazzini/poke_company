"""
Monte Carlo Tree Search (MCTS) module for the PTCG agent.

MCTS is used selectively for high-stakes decisions — primarily attack
choices in the late game when 1-2 prize cards remain — where the extra
search depth justifies the compute cost within the engine's time budget.

The search uses UCB1 for node selection and a lightweight board evaluation
heuristic for rollout simulation (no full game tree traversal).
"""

from __future__ import annotations

import math
import random
import time
from typing import Optional


# ---------------------------------------------------------------------------
# Tree node
# ---------------------------------------------------------------------------

class MCTSNode:
    """A single node in the MCTS tree representing one possible action."""

    __slots__ = ("action", "parent", "children", "visits", "value", "untried")

    def __init__(
        self,
        action:  Optional[int],
        parent:  Optional["MCTSNode"],
        untried: list[int],
    ) -> None:
        self.action:   Optional[int]       = action   # option index that led here
        self.parent:   Optional[MCTSNode]  = parent
        self.children: list[MCTSNode]      = []
        self.visits:   int                 = 0
        self.value:    float               = 0.0
        self.untried:  list[int]           = list(untried)

    # --- UCB1 selection score ---

    @property
    def is_fully_expanded(self) -> bool:
        return len(self.untried) == 0

    @property
    def ucb1(self) -> float:
        """Upper confidence bound used to balance exploration vs exploitation."""
        if self.visits == 0:
            return float("inf")
        parent_visits = self.parent.visits if self.parent else self.visits
        exploit = self.value / self.visits
        explore = math.sqrt(2 * math.log(max(parent_visits, 1)) / self.visits)
        return exploit + explore

    # --- Tree operations ---

    def best_child(self) -> "MCTSNode":
        """Return the child with the highest UCB1 score."""
        return max(self.children, key=lambda c: c.ucb1)

    def expand(self) -> "MCTSNode":
        """Add one unexplored child and return it."""
        action = self.untried.pop(random.randrange(len(self.untried)))
        child = MCTSNode(action=action, parent=self, untried=[])
        self.children.append(child)
        return child

    def backpropagate(self, reward: float) -> None:
        """Walk up to the root, updating visit counts and accumulated value."""
        node: Optional[MCTSNode] = self
        while node is not None:
            node.visits += 1
            node.value  += reward
            node = node.parent


# ---------------------------------------------------------------------------
# Board evaluation heuristic (used as the rollout estimator)
# ---------------------------------------------------------------------------

def _evaluate_board(obs_dict: dict) -> float:
    """
    Estimate the win probability for the agent (player index 0) based on
    the current board state alone — no simulation of future moves.

    Returns a value in [0.01, 0.99]: above 0.5 means we are ahead.

    Factors considered:
      - Prize card differential (most important)
      - Total HP on field (measures board presence)
      - Energy on field (measures offensive readiness)
    """
    try:
        current = obs_dict.get("current")
        if not current:
            return 0.5

        players = current.get("players", [])
        if len(players) < 2:
            return 0.5

        idx = current.get("yourIndex", 0)
        me  = players[idx]
        opp = players[1 - idx]

        # Prize differential: fewer prizes remaining means closer to winning
        my_prizes  = len(me.get("prize",  [3, 3, 3]))
        opp_prizes = len(opp.get("prize", [3, 3, 3]))
        prize_score = (3 - my_prizes) / 3 - (3 - opp_prizes) / 3

        # HP differential: more HP on field means more board resilience
        def total_hp(player: dict) -> int:
            return sum(
                slot.get("hp", 0)
                for slot in player.get("active", []) + player.get("bench", [])
            )

        my_hp  = total_hp(me)
        opp_hp = total_hp(opp)
        hp_total = my_hp + opp_hp
        hp_score = (my_hp - opp_hp) / hp_total if hp_total > 0 else 0.0

        # Energy differential: more energy means more attack options
        def total_energy(player: dict) -> int:
            return sum(
                len(slot.get("energies", []))
                for slot in player.get("active", []) + player.get("bench", [])
            )

        my_en  = total_energy(me)
        opp_en = total_energy(opp)
        en_total = my_en + opp_en
        en_score = (my_en - opp_en) / en_total if en_total > 0 else 0.0

        # Weighted combination (prizes matter most)
        value = 0.5 + 0.45 * prize_score + 0.30 * hp_score + 0.10 * en_score
        return max(0.01, min(0.99, value))

    except Exception:
        return 0.5


# ---------------------------------------------------------------------------
# MCTS search
# ---------------------------------------------------------------------------

def mcts_select(obs_dict: dict, time_budget_ms: int = 400) -> list[int]:
    """
    Run MCTS for up to `time_budget_ms` milliseconds and return the index
    of the action with the highest visit count (most robust choice).

    Falls back to a random legal action if the search fails.
    """
    try:
        sel      = obs_dict.get("select", {})
        options  = sel.get("option", [])
        min_c    = max(sel.get("minCount", 1), 1)

        if not options:
            return []

        n_opts   = len(options)
        root     = MCTSNode(action=None, parent=None, untried=list(range(n_opts)))
        deadline = time.monotonic() + time_budget_ms / 1000.0

        while time.monotonic() < deadline:
            node = root

            # Selection: descend tree using UCB1 until a non-fully-expanded node
            while node.is_fully_expanded and node.children:
                node = node.best_child()

            # Expansion: add one new child from untried actions
            if node.untried:
                node = node.expand()

            # Simulation: evaluate the resulting state heuristically
            reward = _evaluate_board(obs_dict)

            # Backpropagation: update all ancestors
            node.backpropagate(reward)

        # Choose the action visited most often (highest confidence)
        if root.children:
            best = max(root.children, key=lambda c: c.visits)
            return [best.action]

        return [random.randrange(n_opts)]

    except Exception:
        sel  = obs_dict.get("select", {})
        opts = sel.get("option", [])
        return [0] if opts else []


# ---------------------------------------------------------------------------
# Integration helper
# ---------------------------------------------------------------------------

def should_use_mcts(obs_dict: dict) -> bool:
    """
    Return True when MCTS is worth the compute cost.

    We only activate it during attack decisions in the late game (1-2 prizes
    remaining), where the quality of a single choice can end the match.
    """
    try:
        sel     = obs_dict.get("select", {})
        options = sel.get("option", [])

        has_attack = any(o.get("type") == "ATTACK" for o in options)
        if not has_attack:
            return False

        current = obs_dict.get("current", {})
        players = current.get("players", []) if current else []
        if len(players) < 2:
            return False

        idx       = current.get("yourIndex", 0)
        my_prizes = len(players[idx].get("prize", []))
        opp_prizes = len(players[1 - idx].get("prize", []))

        return my_prizes <= 2 or opp_prizes <= 2

    except Exception:
        return False
