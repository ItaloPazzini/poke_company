"""
PTCG AI Battle Challenge — Dragapult ex Agent
Estratégia: Espalhar dano com Phantom Dive e coletar prêmios eficientemente.

Deck: Dragapult ex + Meowth ex (suporte)
Ataque principal: Phantom Dive (60 ao ativo + 60 espalhado ao banco adversário)
"""
import csv
import os

# ─────────────────────────────────────────────────────────────
# Deck
# ─────────────────────────────────────────────────────────────

def _load_deck() -> list:
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "deck.csv")
    ids = []
    with open(path, newline="") as f:
        for row in csv.reader(f):
            for cell in row:
                cell = cell.strip()
                if cell:
                    ids.append(int(cell))
    return ids[:60]

MY_DECK: list = _load_deck()

# ─────────────────────────────────────────────────────────────
# Observação tipada
# ─────────────────────────────────────────────────────────────

class _Pokemon:
    __slots__ = ("id", "hp", "energies", "tools", "energy_cards")

    def __init__(self, d: dict):
        self.id = d.get("id", 0)
        self.hp = d.get("hp", 0)
        self.energies = d.get("energies", [])
        self.tools = d.get("tools", [])
        self.energy_cards = d.get("energyCards", [])

    @property
    def energy_count(self) -> int:
        return len(self.energies)

    @property
    def has_tool(self) -> bool:
        return bool(self.tools)


class _Player:
    __slots__ = ("active", "bench", "hand", "discard", "deck_count", "prizes")

    def __init__(self, d: dict):
        self.active = [_Pokemon(p) for p in d.get("active", [])]
        self.bench = [_Pokemon(p) for p in d.get("bench", [])]
        self.hand = [c.get("id", 0) for c in d.get("hand", [])]
        self.discard = [c.get("id", 0) for c in d.get("discard", [])]
        self.deck_count = d.get("deckCount", 0)
        self.prizes = len(d.get("prize", []))


class _Select:
    __slots__ = ("context", "type", "min_count", "max_count", "options")

    def __init__(self, d: dict):
        self.context = d.get("context", "")
        self.type = d.get("type", "")
        self.min_count = d.get("minCount", 1)
        self.max_count = d.get("maxCount", 1)
        self.options = d.get("option", [])


class _Obs:
    __slots__ = ("logs", "select", "me", "opp", "turn", "energy_attached", "stadium")

    def __init__(self, obs_dict: dict):
        self.logs = obs_dict.get("logs", [])
        sel = obs_dict.get("select")
        self.select = _Select(sel) if sel else None
        current = obs_dict.get("current")
        if current:
            players = current.get("players", [])
            self.me = _Player(players[0]) if len(players) > 0 else None
            self.opp = _Player(players[1]) if len(players) > 1 else None
            self.turn = current.get("turn", 0)
            self.energy_attached = current.get("energyAttached", False)
            self.stadium = current.get("stadium", [])
        else:
            self.me = self.opp = None
            self.turn = 0
            self.energy_attached = False
            self.stadium = []


# ─────────────────────────────────────────────────────────────
# Conhecimento de cartas
# ─────────────────────────────────────────────────────────────

# Linha evolutiva Dragapult ex
DREEPY_IDS = {119}
DRAKLOAK_IDS = {120}
DRAGAPULT_EX_IDS = {121}

# Pokemon de suporte
MEOWTH_EX_IDS = {235}

# Todas as cartas ex (dão 2 prêmios ao serem derrotadas)
EX_POKEMON_IDS = {121, 235}

# Trainers
RARE_CANDY_IDS = {1079}
POKE_FLUTE_IDS = {1097}
POKEBALL_IDS = {1086}
PROFESSORS_RESEARCH_IDS = {1120}
PROFESSORS_RESEARCH2_IDS = {1121}
MANUAL_IDS = {1152}
GIOVANNIS_IDS = {1182}
IONO_IDS = {1198}
LILLIE_IDS = {1227}
LEAF_IDS = {1210}
BUDEW_IDS = {1256}
TOOL1_IDS = {1080}
TOOL2_IDS = {1156}

# ID do ataque Phantom Dive (60 ao ativo + 60 ao banco adversário)
PHANTOM_DIVE_ATTACK_ID = 154

# Pokemon que bloqueiam dano de banco (imunidades conhecidas)
NO_BENCH_DAMAGE_IDS = {
    # Drednaw, Milotic ex, etc. — a ser expandido conforme meta
}

# Tipos de opção
OPT_PLAY = "PLAY"
OPT_EVOLVE = "EVOLVE"
OPT_ATTACH = "ATTACH"
OPT_ABILITY = "ABILITY"
OPT_ATTACK = "ATTACK"
OPT_RETREAT = "RETREAT"
OPT_END = "END"
OPT_PASS = "PASS"
OPT_YES = "YES"
OPT_NO = "NO"


# ─────────────────────────────────────────────────────────────
# Política heurística
# ─────────────────────────────────────────────────────────────

def _opt_type(opt: dict) -> str:
    return opt.get("type", "")


def _legal_fallback(select: _Select) -> list:
    """Sempre retorna uma resposta legal válida."""
    n = max(select.min_count, 1)
    return list(range(min(n, len(select.options))))


def _legal_fallback_from_dict(obs_dict: dict) -> list:
    sel = obs_dict.get("select") or {}
    min_c = max(sel.get("minCount", 1), 1)
    opts = sel.get("option", [])
    return list(range(min(min_c, len(opts))))


def _score_hand_card(card_id: int, obs: _Obs) -> int:
    me = obs.me
    if not me:
        return 500

    my_ids = {p.id for p in me.active + me.bench}
    hand_ids = set(me.hand)

    dragapult_in_play = bool(DRAGAPULT_EX_IDS & my_ids)
    drakloak_in_play = bool(DRAKLOAK_IDS & my_ids)
    dreepy_in_play = bool(DREEPY_IDS & my_ids)

    # Linha evolutiva — prioridade máxima
    if card_id in DRAGAPULT_EX_IDS:
        return 50000 if drakloak_in_play else 8000
    if card_id in DRAKLOAK_IDS:
        return 30000 if dreepy_in_play else 3000
    if card_id in DREEPY_IDS:
        # Não colocar no banco se já temos Dragapult ex em jogo
        return 18000 if not dragapult_in_play else -100000

    # Rare Candy: 75k se tiver Dreepy evoluível + Dragapult ex na mão
    if card_id in RARE_CANDY_IDS:
        has_dragapult_in_hand = bool(DRAGAPULT_EX_IDS & hand_ids - {card_id})
        return 75000 if (dreepy_in_play and has_dragapult_in_hand) else 5000

    # Suporte
    if card_id in MEOWTH_EX_IDS:
        return 20000 if not dragapult_in_play else 8000

    # Trainers de draw/busca
    if card_id in POKEBALL_IDS:
        return 15000
    if card_id in (PROFESSORS_RESEARCH_IDS | PROFESSORS_RESEARCH2_IDS):
        return 12000

    # Iono: muito forte quando estamos atrás em prêmios
    if card_id in IONO_IDS:
        my_p = obs.me.prizes if obs.me else 3
        opp_p = obs.opp.prizes if obs.opp else 3
        return 40000 if opp_p < my_p else 8000

    # Buff de dano — quase sempre útil
    if card_id in GIOVANNIS_IDS:
        return 35000

    # Outros trainers
    if card_id in MANUAL_IDS:
        return 20000
    if card_id in LILLIE_IDS:
        return 14000
    if card_id in (TOOL1_IDS | TOOL2_IDS):
        return 30000
    if card_id in POKE_FLUTE_IDS:
        return 10000
    if card_id in LEAF_IDS:
        return 8000

    return 500


def _score_attach(opt: dict, obs: _Obs) -> int:
    me = obs.me
    if not me:
        return 20000

    # Ferramentas têm prioridade
    if opt.get("isTool", False):
        return 60000

    in_play_area = opt.get("inPlayArea", "")
    target_idx = opt.get("inPlayIndex", -1)

    # Energia ao Dragapult ex ativo
    if in_play_area == "ACTIVE" and me.active:
        poke = me.active[0]
        if poke.id in DRAGAPULT_EX_IDS:
            return 25000 if poke.energy_count < 3 else 10000

    # Energia ao Dragapult ex no banco (preparando próximo atacante)
    if in_play_area == "BENCH" and 0 <= target_idx < len(me.bench):
        poke = me.bench[target_idx]
        if poke.id in DRAGAPULT_EX_IDS:
            return 22000 if poke.energy_count < 3 else 8000

    return 20000


def _score_attack(opt: dict, obs: _Obs) -> int:
    opp = obs.opp
    if not opp:
        return 10000

    attack_id = opt.get("attackId", 0)
    opp_active_hp = opp.active[0].hp if opp.active else 999

    # Phantom Dive: avalia o valor de espalhar 60 de dano no banco
    if attack_id == PHANTOM_DIVE_ATTACK_ID:
        bench = opp.bench
        near_ko = sum(1 for p in bench if p.hp <= 60 and p.id not in NO_BENCH_DAMAGE_IDS)
        ex_near_ko = sum(1 for p in bench if p.hp <= 60 and p.id in EX_POKEMON_IDS)

        score = 30000
        score += near_ko * 15000      # cada KO garantido no banco
        score += ex_near_ko * 20000   # KO em ex = 2 prêmios
        if opp_active_hp <= 200:      # ativo também pode ser derrubado
            score += 10000
        return score

    # Ataque genérico — bom se mata o ativo
    if opp_active_hp <= 130:
        return 40000
    return 15000


def _score_evolve(opt: dict, obs: _Obs) -> int:
    card_id = opt.get("cardId", 0)
    if card_id in DRAGAPULT_EX_IDS:
        return 90000
    if card_id in DRAKLOAK_IDS:
        return 70000
    return 50000


def _score_retreat(obs: _Obs) -> int:
    me = obs.me
    if not me or not me.active or not me.bench:
        return 5000

    active = me.active[0]
    dragapult_ready = any(
        p.id in DRAGAPULT_EX_IDS and p.energy_count >= 2
        for p in me.bench
    )
    # Recuar só vale a pena se ativo está muito fraco e Dragapult está pronto no banco
    if active.hp <= 40 and dragapult_ready:
        return 35000
    return 3000


def _score_option(opt: dict, obs: _Obs) -> int:
    t = _opt_type(opt)
    if t == OPT_EVOLVE:
        return 100000 + _score_evolve(opt, obs)
    if t == OPT_PLAY:
        return _score_hand_card(opt.get("cardId", 0), obs)
    if t == OPT_ATTACH:
        return _score_attach(opt, obs)
    if t == OPT_ABILITY:
        return 45000
    if t == OPT_ATTACK:
        return _score_attack(opt, obs)
    if t == OPT_RETREAT:
        return _score_retreat(obs)
    if t == OPT_END:
        return 1
    if t == OPT_YES:
        return 1000
    if t in (OPT_PASS, OPT_NO):
        return 0
    return 500


def _policy(obs_dict: dict) -> list:
    obs = _Obs(obs_dict)
    select = obs.select

    if select is None:
        return MY_DECK

    options = select.options
    if not options:
        return []

    # Seleção de deck
    if select.context in ("DECK_SELECTION", "DECK"):
        return MY_DECK

    # Decisões YES/NO: default YES (maioria dos efeitos é benéfica para nós)
    if select.type == "YES_NO":
        yes_idx = [i for i, o in enumerate(options) if _opt_type(o) == OPT_YES]
        return yes_idx if yes_idx else [0]

    # Pontua todas as opções e escolhe a melhor
    scored = sorted(
        enumerate(options),
        key=lambda ix: -_score_option(ix[1], obs)
    )

    n = max(select.min_count, 1)
    return [i for i, _ in scored[:n]]


# ─────────────────────────────────────────────────────────────
# Diagnóstico interno
# ─────────────────────────────────────────────────────────────

_DIAG: dict = {
    "decisions": 0,
    "policy_ok": 0,
    "policy_fallback": 0,
    "obs_fallback": 0,
    "errors": [],
}


def _record_error(exc: Exception) -> None:
    entry = f"{type(exc).__name__}: {exc}"
    if entry not in _DIAG["errors"]:
        _DIAG["errors"].append(entry)


# ─────────────────────────────────────────────────────────────
# Entry point exigido pela engine cabt
# ─────────────────────────────────────────────────────────────

def agent(obs_dict: dict) -> list:
    """
    Contrato: agent(obs_dict) -> list[int]
    Retorna índices das opções selecionadas. Nunca lança exceção.
    """
    _DIAG["decisions"] += 1
    try:
        # Atalho para seleção de deck (select ausente)
        if obs_dict.get("select") is None:
            return MY_DECK

        result = _policy(obs_dict)
        _DIAG["policy_ok"] += 1
        return result

    except Exception as exc:
        _record_error(exc)
        _DIAG["policy_fallback"] += 1

    # Fallback de segurança via obs tipada
    try:
        obs = _Obs(obs_dict)
        if obs.select:
            return _legal_fallback(obs.select)
    except Exception as exc2:
        _record_error(exc2)
        _DIAG["obs_fallback"] += 1

    # Fallback absoluto: nunca falha
    return _legal_fallback_from_dict(obs_dict)
