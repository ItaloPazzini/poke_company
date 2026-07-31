"""
Dragapult ex agent for the Pokemon TCG AI Battle Challenge.

Strategy: Dragapult ex's "Phantom Dive" attack deals 60 damage to the
opponent's active Pokemon and 20 damage to each chosen bench target.
The agent prioritises setting up Dragapult ex quickly via Rare Candy,
then spreads bench damage to accumulate knock-outs across multiple turns.

Deck archetype: Dragapult ex spread + Crushing Hammer disruption.
"""

import csv
import os


# ---------------------------------------------------------------------------
# Deck loading
# ---------------------------------------------------------------------------

def _load_deck() -> list[int]:
    """Read the 60 card IDs from deck.csv, ignoring blank lines."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "deck.csv")
    ids: list[int] = []
    with open(path, newline="") as f:
        for row in csv.reader(f):
            for cell in row:
                cell = cell.strip()
                if cell:
                    ids.append(int(cell))
    return ids[:60]


MY_DECK: list[int] = _load_deck()


# ---------------------------------------------------------------------------
# Card IDs
# ---------------------------------------------------------------------------

# --- Pokemon ---
DREEPY_IDS       = frozenset({119})          # Basic Ghost-type (starts the evolution line)
DRAKLOAK_IDS     = frozenset({120})          # Stage 1 (bridges Dreepy -> Dragapult ex)
DRAGAPULT_EX_IDS = frozenset({121})          # Stage 2 ex — main attacker (Phantom Dive)
FEZANDIPITI_EX_IDS = frozenset({140})        # Secondary ex attacker / bench filler
LATIAS_EX_IDS    = frozenset({184})          # Provides free retreat / utility
BUDEW_IDS        = frozenset({235})          # Utility basic; pulled by Poffin early game

# Meowth ex is absent from the deck list but kept here for recognition
MEOWTH_EX_IDS    = frozenset({1071})

# All ex Pokemon give 2 prize cards when knocked out
EX_POKEMON_IDS   = frozenset({121, 140, 184, 1071})

# --- Trainer items ---
RARE_CANDY_IDS      = frozenset({1079})  # Evolve Basic directly to Stage 2 (skip Stage 1)
UNFAIR_STAMP_IDS    = frozenset({1080})  # Reset opponent hand when leading on prizes
BUDDY_POFFIN_IDS    = frozenset({1086})  # Search deck for 2 Basic Pokemon (Dreepy + Budew)
NIGHT_STRETCHER_IDS = frozenset({1097})  # Retrieve 1 Pokemon from discard to hand
CRUSHING_HAMMER_IDS = frozenset({1120})  # Coin flip: discard 1 energy from any opponent Pokemon
ULTRA_BALL_IDS      = frozenset({1121})  # Discard 2 cards; search deck for any Pokemon

# --- Supporter cards ---
BOSS_ORDERS_IDS   = frozenset({1182})   # Force opponent's bench Pokemon to active (gust)
CRISPIN_IDS       = frozenset({1198})   # Attach 2 Basic Energy from discard to 1 Pokemon
BROCK_SCOUTING_IDS = frozenset({1210})  # Search deck for 3 cards
LILLIE_DET_IDS    = frozenset({1227})   # Draw until you have 6 cards in hand

# --- Stadium ---
TEAM_ROCKET_WT_IDS = frozenset({1256})  # Reduces hand size limit for opponent

# --- Energy ---
FIRE_ENERGY_IDS    = frozenset({2})
PSYCHIC_ENERGY_IDS = frozenset({5})

# --- Pokemon immune to bench damage (known meta interactions) ---
# These cards have abilities or rule-box effects that block spread damage.
NO_BENCH_DAMAGE_IDS = frozenset()   # Populated as meta evolves


# ---------------------------------------------------------------------------
# Option type constants (mirrors api.OptionType from the engine)
# ---------------------------------------------------------------------------

OPT_PLAY    = "PLAY"
OPT_EVOLVE  = "EVOLVE"
OPT_ATTACH  = "ATTACH"
OPT_ABILITY = "ABILITY"
OPT_ATTACK  = "ATTACK"
OPT_RETREAT = "RETREAT"
OPT_END     = "END"
OPT_YES     = "YES"
OPT_NO      = "NO"


# ---------------------------------------------------------------------------
# Typed wrappers for the observation dictionary
# ---------------------------------------------------------------------------

class _Pokemon:
    """Lightweight wrapper around a Pokemon entry in the board state."""

    __slots__ = ("id", "hp", "energies", "tools", "energy_cards")

    def __init__(self, d: dict) -> None:
        self.id           = d.get("id", 0)
        self.hp           = d.get("hp", 0)
        self.energies     = d.get("energies", [])
        self.tools        = d.get("tools", [])
        self.energy_cards = d.get("energyCards", [])

    @property
    def energy_count(self) -> int:
        return len(self.energies)

    @property
    def has_tool(self) -> bool:
        return bool(self.tools)


class _Player:
    """Snapshot of one player's board (hand, active, bench, prizes, deck)."""

    __slots__ = ("active", "bench", "hand", "discard", "deck_count", "prizes")

    def __init__(self, d: dict) -> None:
        self.active     = [_Pokemon(p) for p in d.get("active", [])]
        self.bench      = [_Pokemon(p) for p in d.get("bench", [])]
        self.hand       = [c.get("id", 0) for c in d.get("hand", [])]
        self.discard    = [c.get("id", 0) for c in d.get("discard", [])]
        self.deck_count = d.get("deckCount", 0)
        self.prizes     = len(d.get("prize", []))  # remaining prizes to collect


class _Select:
    """The current decision the engine is asking the agent to make."""

    __slots__ = ("context", "type", "min_count", "max_count", "options")

    def __init__(self, d: dict) -> None:
        self.context   = d.get("context", "")
        self.type      = d.get("type", "")
        self.min_count = d.get("minCount", 1)
        self.max_count = d.get("maxCount", 1)
        self.options   = d.get("option", [])


class _Obs:
    """Full observation for a single decision point."""

    __slots__ = ("logs", "select", "me", "opp", "turn", "energy_attached", "stadium")

    def __init__(self, obs_dict: dict) -> None:
        self.logs = obs_dict.get("logs", [])

        sel = obs_dict.get("select")
        self.select = _Select(sel) if sel else None

        current = obs_dict.get("current")
        if current:
            # yourIndex tells us which player slot belongs to us.
            # Default to 0 when absent (Kaggle environment always provides it).
            idx     = current.get("yourIndex", 0)
            players = current.get("players", [])
            self.me  = _Player(players[idx])     if len(players) > idx     else None
            self.opp = _Player(players[1 - idx]) if len(players) > 1 - idx else None
            self.turn             = current.get("turn", 0)
            self.energy_attached  = current.get("energyAttached", False)
            self.stadium          = current.get("stadium", [])
        else:
            self.me = self.opp = None
            self.turn = 0
            self.energy_attached  = False
            self.stadium          = []


# ---------------------------------------------------------------------------
# Fallback helpers — these must never raise
# ---------------------------------------------------------------------------

def _legal_fallback(select: _Select) -> list[int]:
    """Return the minimum legal selection: the first minCount option indices."""
    n = max(select.min_count, 1)
    return list(range(min(n, len(select.options))))


def _legal_fallback_from_dict(obs_dict: dict) -> list[int]:
    """Fallback used when even _Obs construction fails."""
    sel   = obs_dict.get("select") or {}
    min_c = max(sel.get("minCount", 1), 1)
    opts  = sel.get("option", [])
    return list(range(min(min_c, len(opts))))


# ---------------------------------------------------------------------------
# Scoring helpers
# ---------------------------------------------------------------------------

def _score_hand_card(card_id: int, obs: _Obs) -> int:
    """
    Return a priority score for playing a given card from hand.

    Higher is better. Negative scores signal that the card should not
    be played voluntarily this turn (e.g. dumping basics when the bench
    is already full of Dragapult's evolution line).
    """
    me  = obs.me
    opp = obs.opp

    if not me:
        return 500

    # Build sets of IDs currently on our field for quick membership checks
    my_on_field  = {p.id for p in me.active + me.bench}
    my_hand_ids  = set(me.hand)

    dragapult_in_play = bool(DRAGAPULT_EX_IDS & my_on_field)
    drakloak_in_play  = bool(DRAKLOAK_IDS & my_on_field)
    dreepy_in_play    = bool(DREEPY_IDS & my_on_field)

    # --- Evolution line ---
    if card_id in DRAGAPULT_EX_IDS:
        # Worth playing whenever we have a Drakloak to evolve
        return 50_000 if drakloak_in_play else 8_000

    if card_id in DRAKLOAK_IDS:
        return 30_000 if dreepy_in_play else 3_000

    if card_id in DREEPY_IDS:
        # Don't flood the bench with basics once Dragapult ex is active —
        # those bench slots are better saved for Fezandipiti / Budew tech.
        return 18_000 if not dragapult_in_play else -100_000

    # --- Rare Candy: direct Basic -> Stage 2 evolution ---
    if card_id in RARE_CANDY_IDS:
        # Maximum value when we can immediately follow with Dragapult ex
        can_skip = dreepy_in_play and bool(DRAGAPULT_EX_IDS & my_hand_ids - {card_id})
        return 75_000 if can_skip else 4_000

    # --- Ultra Ball: search any Pokemon from deck ---
    if card_id in ULTRA_BALL_IDS:
        # High priority when we still need evolution pieces
        return 30_000 if not dragapult_in_play else 12_000

    # --- Buddy-Buddy Poffin: search 2 Basics (Dreepy + Budew) ---
    if card_id in BUDDY_POFFIN_IDS:
        return 20_000 if not dreepy_in_play else 8_000

    # --- Crushing Hammer: discard an opponent energy (coin flip) ---
    if card_id in CRUSHING_HAMMER_IDS:
        # Most valuable when the opponent is close to attacking
        opp_energies = sum(p.energy_count for p in opp.active + opp.bench) if opp else 0
        return 28_000 if opp_energies >= 1 else 5_000

    # --- Unfair Stamp: reset opponent hand when we lead on prizes ---
    if card_id in UNFAIR_STAMP_IDS:
        my_p  = me.prizes  if me  else 3
        opp_p = opp.prizes if opp else 3
        # Only effective when opponent has fewer prizes (i.e. they're ahead)
        return 80_000 if opp_p < my_p else 2_000

    # --- Boss Orders: gust a bench target to active ---
    if card_id in BOSS_ORDERS_IDS:
        # Excellent when opponent has a low-HP bench Pokemon we can KO
        if opp and opp.bench:
            low_hp_target = any(b.hp <= 80 for b in opp.bench)
            return 60_000 if low_hp_target else 25_000
        return 10_000

    # --- Crispin: attach 2 Basic Energies from discard to 1 Pokemon ---
    if card_id in CRISPIN_IDS:
        # High value when our discard has energies and active needs them
        energy_in_discard = sum(
            1 for c in me.discard
            if c in (FIRE_ENERGY_IDS | PSYCHIC_ENERGY_IDS)
        )
        return 40_000 if energy_in_discard >= 2 else 15_000

    # --- Night Stretcher: recover 1 Pokemon from discard ---
    if card_id in NIGHT_STRETCHER_IDS:
        return 18_000

    # --- Brock's Scouting: search deck for 3 cards ---
    if card_id in BROCK_SCOUTING_IDS:
        return 12_000

    # --- Lillie's Determination: draw until 6 cards ---
    if card_id in LILLIE_DET_IDS:
        hand_size = len(me.hand)
        return 18_000 if hand_size < 4 else 10_000

    # --- Secondary attackers & bench support ---
    if card_id in FEZANDIPITI_EX_IDS:
        return 20_000 if not dragapult_in_play else 8_000

    if card_id in LATIAS_EX_IDS:
        return 15_000

    if card_id in BUDEW_IDS:
        return 12_000

    # --- Team Rocket Watchtower: stadium disruption ---
    if card_id in TEAM_ROCKET_WT_IDS:
        return 10_000

    return 500


def _score_attach(opt: dict, obs: _Obs) -> int:
    """
    Score an energy or tool attachment.

    Tools are always high priority. Energy attachment is valued based on
    how close the target is to being able to attack.
    """
    me = obs.me
    if not me:
        return 20_000

    # Tools have fixed high priority regardless of target
    if opt.get("isTool", False):
        return 60_000

    in_play_area = opt.get("inPlayArea", "")
    target_idx   = opt.get("inPlayIndex", -1)

    # Attaching to our active Dragapult ex is the primary use of energy
    if in_play_area == "ACTIVE" and me.active:
        poke = me.active[0]
        if poke.id in DRAGAPULT_EX_IDS:
            # Phantom Dive costs 2 energy; avoid over-loading beyond that
            return 25_000 if poke.energy_count < 2 else 10_000

    # Charging a benched Dragapult ex so it can take over next turn
    if in_play_area == "BENCH" and 0 <= target_idx < len(me.bench):
        poke = me.bench[target_idx]
        if poke.id in DRAGAPULT_EX_IDS:
            return 22_000 if poke.energy_count < 2 else 8_000

    return 18_000


def _phantom_dive_value(obs: _Obs) -> int:
    """
    Estimate the strategic value of using Phantom Dive this turn.

    Phantom Dive deals 60 to the active + 20 damage counters spread
    across the opponent's bench (player chooses targets). Score increases
    when bench Pokemon are close to being knocked out.
    """
    opp = obs.opp
    if not opp:
        return 10_000

    opp_active_hp = opp.active[0].hp if opp.active else 999

    # Count bench targets within KO range of the 20-damage spread
    eligible_bench = [
        b for b in opp.bench
        if b.hp > 0 and b.id not in NO_BENCH_DAMAGE_IDS
    ]
    near_ko    = sum(1 for b in eligible_bench if b.hp <= 20)
    ex_near_ko = sum(1 for b in eligible_bench if b.hp <= 20 and b.id in EX_POKEMON_IDS)

    score = 30_000
    score += near_ko    * 15_000   # each guaranteed bench KO
    score += ex_near_ko * 20_000   # extra weight for 2-prize ex targets

    # Active Pokemon kill bonus
    if opp_active_hp <= 60:        # straight KO on active
        score += 20_000
    elif opp_active_hp <= 200:     # setting up a follow-up KO
        score += 8_000

    return score


def _score_attack(opt: dict, obs: _Obs) -> int:
    """Return a score for a given attack option."""
    attack_id = opt.get("attackId", 0)

    # Phantom Dive receives dedicated spread-damage evaluation
    if attack_id == 154:
        return _phantom_dive_value(obs)

    # Generic attack: value rises sharply when we can KO the active
    opp = obs.opp
    opp_active_hp = opp.active[0].hp if (opp and opp.active) else 999
    return 40_000 if opp_active_hp <= 120 else 12_000


def _score_evolve(opt: dict) -> int:
    """Evolving is almost always the highest-priority action in a turn."""
    card_id = opt.get("cardId", 0)
    if card_id in DRAGAPULT_EX_IDS:
        return 90_000   # final evolution — enables Phantom Dive
    if card_id in DRAKLOAK_IDS:
        return 70_000   # intermediate step
    return 50_000


def _score_retreat(obs: _Obs) -> int:
    """
    Retreating is only worthwhile when our active is nearly dead and a
    ready Dragapult ex is waiting on the bench.
    """
    me = obs.me
    if not me or not me.active or not me.bench:
        return 3_000

    active_hp     = me.active[0].hp
    backup_ready  = any(
        p.id in DRAGAPULT_EX_IDS and p.energy_count >= 2
        for p in me.bench
    )
    return 35_000 if (active_hp <= 40 and backup_ready) else 3_000


def _score_option(opt: dict, obs: _Obs) -> int:
    """Dispatch to a type-specific scorer and return a numeric priority."""
    t = opt.get("type", "")

    if t == OPT_EVOLVE:
        # Evolution always outranks attacking — it enables better attacks
        return 100_000 + _score_evolve(opt)

    if t == OPT_PLAY:
        return _score_hand_card(opt.get("cardId", 0), obs)

    if t == OPT_ATTACH:
        return _score_attach(opt, obs)

    if t == OPT_ABILITY:
        return 45_000   # abilities are almost always worth triggering

    if t == OPT_ATTACK:
        return _score_attack(opt, obs)

    if t == OPT_RETREAT:
        return _score_retreat(obs)

    if t == OPT_END:
        return 1        # never end turn voluntarily while actions remain

    if t == OPT_YES:
        return 1_000    # default YES for beneficial effects

    if t in (OPT_NO, "PASS"):
        return 0

    return 500


# ---------------------------------------------------------------------------
# Policy
# ---------------------------------------------------------------------------

def _policy(obs_dict: dict) -> list[int]:
    """
    Core decision logic.

    Builds an _Obs from the raw dict, scores every legal option, and
    returns the indices of the best minCount options (highest score wins).
    """
    obs    = _Obs(obs_dict)
    select = obs.select

    if select is None:
        # Deck-selection phase: return our 60-card list
        return MY_DECK

    options = select.options
    if not options:
        return []

    # Explicit deck selection contexts
    if select.context in ("DECK_SELECTION", "DECK"):
        return MY_DECK

    # YES/NO prompts: choose YES by default (nearly all effects benefit us)
    if select.type == "YES_NO":
        yes_indices = [i for i, o in enumerate(options) if o.get("type") == OPT_YES]
        return yes_indices if yes_indices else [0]

    # Score all options and select the top minCount
    scored = sorted(enumerate(options), key=lambda ix: -_score_option(ix[1], obs))
    n = max(select.min_count, 1)
    return [i for i, _ in scored[:n]]


# ---------------------------------------------------------------------------
# Diagnostics (non-critical; useful for offline analysis)
# ---------------------------------------------------------------------------

_DIAG: dict = {
    "decisions":        0,
    "policy_ok":        0,
    "policy_fallback":  0,
    "obs_fallback":     0,
    "errors":           [],
}


def _record_error(exc: Exception) -> None:
    entry = f"{type(exc).__name__}: {exc}"
    if entry not in _DIAG["errors"]:
        _DIAG["errors"].append(entry)


# ---------------------------------------------------------------------------
# Engine entry point
# ---------------------------------------------------------------------------

def agent(obs_dict: dict) -> list[int]:
    """
    Required contract: agent(obs_dict: dict) -> list[int]

    Returns a list of option indices (0-based) for the engine to execute.
    For deck selection, returns 60 card IDs instead.

    This function must never raise an exception — the engine would
    disqualify a submission that errors out during a match.
    """
    _DIAG["decisions"] += 1

    try:
        # Fast path: deck-return shortcut (select key is absent)
        if obs_dict.get("select") is None:
            return MY_DECK

        result = _policy(obs_dict)
        _DIAG["policy_ok"] += 1
        return result

    except Exception as exc:
        _record_error(exc)
        _DIAG["policy_fallback"] += 1

    # First fallback: parse obs safely and return a legal selection
    try:
        obs = _Obs(obs_dict)
        if obs.select:
            return _legal_fallback(obs.select)
    except Exception as exc2:
        _record_error(exc2)
        _DIAG["obs_fallback"] += 1

    # Last resort: read minCount directly from the raw dict
    return _legal_fallback_from_dict(obs_dict)
