"""
Avaliação local do agente PTCG.
Executa partidas simuladas e reporta win rate.

Uso:
    python eval.py              # 20 partidas contra agente aleatório
    python eval.py --games 100  # 100 partidas
    python eval.py --mcts       # habilita MCTS para ataques críticos
"""
import argparse
import random
import sys
import time
from typing import Callable

# Tenta importar o agente local
sys.path.insert(0, ".")
from main import agent as our_agent, MY_DECK, _Obs, _legal_fallback_from_dict


# ─────────────────────────────────────────────────────────────
# Simulador de partida simplificado (sem engine cabt)
# ─────────────────────────────────────────────────────────────

def _make_pokemon(pid: int, hp: int = 120, energies: int = 0) -> dict:
    return {
        "id": pid,
        "hp": hp,
        "energies": [{"type": "P"}] * energies,
        "tools": [],
        "energyCards": [],
    }


def _make_player(deck_ids: list, prizes: int = 3) -> dict:
    basic_ids = deck_ids[:4]
    return {
        "active": [_make_pokemon(basic_ids[0], hp=120, energies=1)],
        "bench": [_make_pokemon(bid, hp=80) for bid in basic_ids[1:3]],
        "hand": [{"id": i} for i in deck_ids[4:8]],
        "discard": [],
        "deckCount": max(0, len(deck_ids) - 8),
        "prize": [{}] * prizes,
    }


def _make_obs(
    turn: int,
    my_deck: list,
    opp_deck: list,
    prizes_me: int = 3,
    prizes_opp: int = 3,
    opp_bench_hp: int = 80,
) -> dict:
    """
    Cria um obs_dict sintético para teste.
    Turn 3+: Dragapult ex está ativo (já evoluído), sem opção de EVOLVE.
    """
    # No simulador, a partir do turno 3 o Dragapult ex já está ativo
    active_id = 121 if turn >= 3 else 119  # Dragapult ex vs Dreepy
    active_energy = 2 if turn >= 3 else 0

    my_active = {
        "id": active_id,
        "hp": 220 if active_id == 121 else 60,
        "energies": [{"type": "P"}] * active_energy,
        "tools": [],
        "energyCards": [],
    }
    opp_active = {"id": 100, "hp": 120, "energies": [{"type": "C"}], "tools": [], "energyCards": []}
    opp_bench = [
        {"id": 101, "hp": opp_bench_hp, "energies": [], "tools": [], "energyCards": []},
        {"id": 102, "hp": opp_bench_hp, "energies": [], "tools": [], "energyCards": []},
    ]

    options = [
        {"type": "ATTACK", "attackId": 154, "index": 0},
        {"type": "END", "index": 1},
        {"type": "ATTACH", "inPlayArea": "ACTIVE", "inPlayIndex": 0, "index": 2},
    ]
    # EVOLVE disponível somente antes do turno 3 (quando ainda é Dreepy/Drakloak)
    if turn == 1:
        options.append({"type": "PLAY", "cardId": 119, "index": 3})
    elif turn == 2:
        options.append({"type": "EVOLVE", "cardId": 120, "index": 3})  # Dreepy -> Drakloak

    return {
        "logs": [],
        "current": {
            "turn": turn,
            "energyAttached": turn >= 2,
            "stadium": [],
            "players": [
                {
                    "active": [my_active],
                    "bench": [],
                    "hand": [{"id": c} for c in [1079, 1182, 1086]],
                    "discard": [],
                    "deckCount": 40,
                    "prize": [{}] * prizes_me,
                },
                {
                    "active": [opp_active],
                    "bench": opp_bench,
                    "hand": [],
                    "discard": [],
                    "deckCount": 40,
                    "prize": [{}] * prizes_opp,
                },
            ],
        },
        "select": {
            "context": "MAIN",
            "type": "CARD",
            "minCount": 1,
            "maxCount": 1,
            "option": options,
        },
    }


def random_agent(obs_dict: dict) -> list:
    """Agente aleatório: escolhe sempre uma opção válida ao acaso."""
    sel = obs_dict.get("select")
    if not sel:
        return list(range(60))
    opts = sel.get("option", [])
    if not opts:
        return []
    n = max(sel.get("minCount", 1), 1)
    chosen = random.sample(range(len(opts)), min(n, len(opts)))
    return chosen


# ─────────────────────────────────────────────────────────────
# Simulação de partida
# ─────────────────────────────────────────────────────────────

def simulate_game(
    our_fn: Callable,
    opp_fn: Callable,
    max_turns: int = 30,
    verbose: bool = False,
) -> str:
    """
    Simula uma partida simplificada. Retorna 'win', 'loss' ou 'draw'.
    Nota: sem a engine cabt real, isso é apenas uma estimativa de comportamento.
    """
    opp_deck = list(range(100, 160))  # deck genérico do oponente

    prizes_me = 3
    prizes_opp = 3

    for turn in range(1, max_turns + 1):
        # Nosso turno
        obs = _make_obs(turn, MY_DECK, opp_deck, prizes_me, prizes_opp)
        try:
            actions = our_fn(obs)
            # Simula impacto: se escolheu ATTACK, reduz prêmio do oponente
            opts = obs["select"]["option"]
            chosen_types = [opts[a]["type"] for a in actions if 0 <= a < len(opts)]
            if "ATTACK" in chosen_types:
                prizes_opp = max(0, prizes_opp - 1)
                if verbose:
                    print(f"  T{turn} (nós): ATTACK → opp prizes = {prizes_opp}")
        except Exception as e:
            if verbose:
                print(f"  T{turn} (nós): ERRO — {e}")

        if prizes_opp == 0:
            return "win"

        # Turno do oponente
        opp_obs = _make_obs(turn, opp_deck, MY_DECK, prizes_opp, prizes_me)
        try:
            opp_actions = opp_fn(opp_obs)
            opp_opts = opp_obs["select"]["option"]
            opp_types = [opp_opts[a]["type"] for a in opp_actions if 0 <= a < len(opp_opts)]
            if "ATTACK" in opp_types:
                prizes_me = max(0, prizes_me - 1)
                if verbose:
                    print(f"  T{turn} (oponente): ATTACK → my prizes = {prizes_me}")
        except Exception as e:
            if verbose:
                print(f"  T{turn} (oponente): ERRO — {e}")

        if prizes_me == 0:
            return "loss"

    return "draw"


# ─────────────────────────────────────────────────────────────
# Runner principal
# ─────────────────────────────────────────────────────────────

def run_eval(n_games: int = 20, verbose: bool = False) -> None:
    print(f"\n{'='*50}")
    print(f"  PTCG Agent - Avaliacao Local ({n_games} partidas)")
    print(f"  Deck: Dragapult ex ({len(MY_DECK)} cartas)")
    print(f"{'='*50}\n")

    results = {"win": 0, "loss": 0, "draw": 0}
    t0 = time.monotonic()

    for i in range(1, n_games + 1):
        result = simulate_game(our_agent, random_agent, verbose=verbose)
        results[result] += 1
        if verbose or i % 5 == 0:
            wr = results["win"] / i * 100
            print(f"  Partida {i:>3}/{n_games}: {result:4s} | Win rate: {wr:.1f}%")

    elapsed = time.monotonic() - t0
    wins = results["win"]
    losses = results["loss"]
    draws = results["draw"]
    wr = wins / n_games * 100

    print(f"\n{'-'*50}")
    print(f"  Resultados: {wins}W / {losses}L / {draws}D")
    print(f"  Win rate  : {wr:.1f}%")
    print(f"  Tempo     : {elapsed:.2f}s ({elapsed/n_games*1000:.1f}ms/partida)")
    print(f"{'-'*50}\n")

    if wr >= 65:
        print("  Status: EXCELENTE — pronto para submissão!")
    elif wr >= 50:
        print("  Status: BOM — considere ajustar heurísticas antes de submeter.")
    else:
        print("  Status: ABAIXO DO ESPERADO — revisar política.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Avaliação local do agente PTCG")
    parser.add_argument("--games", type=int, default=20, help="Número de partidas")
    parser.add_argument("--verbose", action="store_true", help="Log detalhado por turno")
    args = parser.parse_args()
    run_eval(n_games=args.games, verbose=args.verbose)
