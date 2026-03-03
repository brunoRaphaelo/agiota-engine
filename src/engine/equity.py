"""
Cálculo de equidade e pot odds.
Usa a Regra do 2 e 4 para estimativa rápida + Monte Carlo para precisão.
"""
import random
from dataclasses import dataclass

# Deck completo
RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "T", "J", "Q", "K"]
SUITS = ["h", "d", "c", "s"]
FULL_DECK = [r + s for r in RANKS for s in SUITS]

# Pontuação de force da mão (simplificada para comparação)
RANK_VALUE = {r: i for i, r in enumerate(RANKS, start=2)}
RANK_VALUE["A"] = 14


@dataclass
class EquityResult:
    equity: float        # 0.0 a 1.0
    outs: int
    method: str          # "rule_of_4", "rule_of_2", "monte_carlo"
    description: str


def count_outs(hero_cards: list[str], board: list[str]) -> int:
    """
    Estimativa simplificada de outs baseada em draws comuns.
    Em produção, substituir por avaliador de mãos completo (ex: treys).
    """
    all_cards = hero_cards + board
    suits = [c[-1] for c in all_cards]
    ranks = [RANK_VALUE.get(c[:-1], 0) for c in all_cards]

    outs = 0

    # Flush draw: 4 cartas do mesmo naipe → 9 outs
    for suit in "hdcs":
        if suits.count(suit) == 4:
            outs = max(outs, 9)
            break

    # Open-ended straight draw: ~8 outs
    sorted_ranks = sorted(set(ranks))
    for i in range(len(sorted_ranks) - 3):
        window = sorted_ranks[i:i+4]
        if window[-1] - window[0] == 3:
            outs = max(outs, 8)

    # Gutshot straight draw: 4 outs
    for i in range(len(sorted_ranks) - 3):
        window = sorted_ranks[i:i+4]
        if window[-1] - window[0] == 4 and len(window) == 4:
            outs = max(outs, 4)

    # Overcards (2 overcards no board com par): ~6 outs
    if len(board) >= 3:
        board_ranks = sorted([RANK_VALUE.get(c[:-1], 0) for c in board])
        hero_ranks = [RANK_VALUE.get(c[:-1], 0) for c in hero_cards]
        if all(hr > max(board_ranks) for hr in hero_ranks):
            outs = max(outs, 6)

    return outs


def rule_of_4_2(hero_cards: list[str], board: list[str]) -> EquityResult:
    """
    Regra do 2 e 4: estimativa rápida de equidade por outs.
    Flop (2 cartas a vir): outs × 4
    Turn (1 carta a vir): outs × 2
    """
    outs = count_outs(hero_cards, board)
    street = len(board)

    if street <= 3:  # Flop ou pré-flop
        equity = min(outs * 4 / 100, 0.98)
        method = "rule_of_4"
        desc = f"{outs} outs × 4 = {equity*100:.0f}% (Flop)"
    else:  # Turn
        equity = min(outs * 2 / 100, 0.98)
        method = "rule_of_2"
        desc = f"{outs} outs × 2 = {equity*100:.0f}% (Turn)"

    return EquityResult(equity=equity, outs=outs, method=method, description=desc)


def pot_odds(call_amount: float, pot_size: float) -> float:
    """
    Retorna o pot odds como fração (0.0 a 1.0).
    Ex: call $25 em pote $100 → 25/(100+25) = 0.20 (20%)
    """
    total = pot_size + call_amount
    if total <= 0:
        return 0.0
    return call_amount / total


def required_equity(call_amount: float, pot_size: float) -> float:
    """Equidade mínima necessária para um call ser EV neutro."""
    return pot_odds(call_amount, pot_size)


def ev_call(equity: float, call_amount: float, pot_size: float) -> float:
    """
    EV de chamar uma aposta.
    EV = equity × (pot + call) - (1 - equity) × call
    """
    win_pot = pot_size + call_amount
    return equity * win_pot - (1 - equity) * call_amount


def monte_carlo_equity(
    hero_cards: list[str],
    board: list[str],
    villain_range_size: int = 50,
    simulations: int = 1000,
) -> EquityResult:
    """
    Simulação Monte Carlo básica para estimar equidade.
    Villain recebe mão aleatória do deck restante.
    Em produção, usar biblioteca treys para avaliação precisa.
    """
    if len(hero_cards) != 2:
        return EquityResult(0.5, 0, "monte_carlo", "Mão do hero incompleta")

    known = set(hero_cards + board)
    deck = [c for c in FULL_DECK if c not in known]

    wins = 0
    ties = 0

    for _ in range(simulations):
        random.shuffle(deck)
        villain_hand = deck[:2]
        remaining = deck[2:]

        # Completa o board até 5 cartas
        cards_needed = 5 - len(board)
        run_board = board + remaining[:cards_needed]

        hero_score = _hand_score(hero_cards, run_board)
        villain_score = _hand_score(villain_hand, run_board)

        if hero_score > villain_score:
            wins += 1
        elif hero_score == villain_score:
            ties += 1

    equity = (wins + ties * 0.5) / simulations
    return EquityResult(
        equity=equity,
        outs=count_outs(hero_cards, board),
        method="monte_carlo",
        description=f"MC {simulations} sims: {equity*100:.1f}% equity",
    )


def _hand_score(hole: list[str], board: list[str]) -> int:
    """
    Avaliador simplificado de mão (sem biblioteca externa).
    Retorna score numérico para comparação. NÃO é preciso para todos os casos.
    Em produção: usar 'treys' ou 'pokerkit'.
    """
    all_cards = hole + board
    ranks = sorted([RANK_VALUE.get(c[:-1], 0) for c in all_cards], reverse=True)
    suits = [c[-1] for c in all_cards]

    # Flush
    for s in "hdcs":
        if suits.count(s) >= 5:
            return 6_000_000 + sum(ranks[:5])

    # Straight (simplificado)
    unique_ranks = sorted(set(ranks), reverse=True)
    for i in range(len(unique_ranks) - 4):
        window = unique_ranks[i:i+5]
        if window[0] - window[4] == 4:
            return 5_000_000 + window[0]

    # Contagem de pares/trinca/quadra
    from collections import Counter
    count = Counter(ranks)
    counts = sorted(count.values(), reverse=True)
    top_ranks = sorted(count.keys(), key=lambda r: (count[r], r), reverse=True)

    if counts[0] == 4:
        return 8_000_000 + top_ranks[0]
    if counts[0] == 3 and counts[1] >= 2:
        return 7_000_000 + top_ranks[0]
    if counts[0] == 3:
        return 4_000_000 + top_ranks[0]
    if counts[0] == 2 and counts[1] == 2:
        return 3_000_000 + top_ranks[0] * 100 + top_ranks[1]
    if counts[0] == 2:
        return 2_000_000 + top_ranks[0]

    return sum(ranks[:5])
