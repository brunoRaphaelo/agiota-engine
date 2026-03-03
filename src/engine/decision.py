"""
Motor de decisão EV+: combina matemática de equidade com perfil psicanalítico.
Saída: sugestão de ação com justificativa.
"""
from dataclasses import dataclass
from typing import Optional

from .equity import rule_of_4_2, pot_odds, ev_call, EquityResult
from .profiler import VillainProfile, describe_stats


@dataclass
class Decision:
    action: str           # "FOLD", "CHECK", "CALL", "BET", "RAISE", "ALL_IN"
    confidence: float     # 0.0 a 1.0
    ev: Optional[float]   # EV estimado em BB
    reasoning: list[str]  # Justificativas
    equity_result: Optional[EquityResult] = None
    villain_profile: Optional[VillainProfile] = None


def decide(
    hero_cards: list[str],
    board: list[str],
    pot: float,
    call_amount: float,
    hero_stack: float,
    villain: Optional[VillainProfile] = None,
    available_actions: Optional[list[str]] = None,
) -> Decision:
    """
    Ponto central de decisão do AgiotaEngine.

    Combina:
    1. Equidade matemática (Regra 2&4 / pot odds)
    2. Ajuste psicanalítico pelo perfil do villain
    3. Considerações de stack/SPR
    """
    reasoning: list[str] = []
    actions = available_actions or ["FOLD", "CALL", "RAISE"]

    # --- 1. MATEMÁTICA BASE ---
    equity_result = rule_of_4_2(hero_cards, board)
    equity = equity_result.equity
    pot_odd = pot_odds(call_amount, pot)
    ev = ev_call(equity, call_amount, pot) if call_amount > 0 else 0.0
    spr = hero_stack / pot if pot > 0 else 99.0

    reasoning.append(f"Equidade estimada: {equity*100:.0f}% | {equity_result.description}")
    reasoning.append(f"Pot Odds: {pot_odd*100:.0f}% | EV call: {ev:+.1f}bb")
    reasoning.append(f"SPR: {spr:.1f}")

    # --- 2. AJUSTE PELO PERFIL DO VILLAIN ---
    profile_modifier = 1.0  # multiplicador de fold equity / value bet sizing

    if villain:
        reasoning.append(f"Villain: {villain.label} | {describe_stats(villain.vpip, villain.pfr, villain.af)}")
        reasoning.append(f"Confiança do perfil: {villain.confidence} ({villain.hands_sample} mãos)")

        if villain.profile == "CALLING_STATION":
            # Não bluffar, value bet max
            profile_modifier = 0.1  # fold equity quase zero
            reasoning.append("Calling Station: fold equity minima. Bluff desaconselhado.")

        elif villain.profile == "ROCK":
            # Fold equity máxima
            profile_modifier = 2.0
            reasoning.append("Rock: fold equity alta. Bluffs rentáveis.")

        elif villain.profile == "LAG":
            # Trapear com mãos fortes
            profile_modifier = 0.7
            reasoning.append("LAG: não force bluffs. Traps com mãos fortes são EV+.")

        elif villain.profile == "TAG":
            # Respeitar apostas, range forte
            profile_modifier = 0.9
            reasoning.append("TAG: range forte quando aposta. Cautela com bluff catchers.")

    # --- 3. DECISÃO ---
    action, confidence = _select_action(
        equity=equity,
        pot_odd=pot_odd,
        ev=ev,
        call_amount=call_amount,
        pot=pot,
        spr=spr,
        profile_modifier=profile_modifier,
        available_actions=actions,
        reasoning=reasoning,
    )

    return Decision(
        action=action,
        confidence=confidence,
        ev=ev,
        reasoning=reasoning,
        equity_result=equity_result,
        villain_profile=villain,
    )


def _select_action(
    equity: float,
    pot_odd: float,
    ev: float,
    call_amount: float,
    pot: float,
    spr: float,
    profile_modifier: float,
    available_actions: list[str],
    reasoning: list[str],
) -> tuple[str, float]:
    """Lógica de seleção de ação com base em todos os fatores."""

    has_call  = "CALL"  in available_actions
    has_check = "CHECK" in available_actions
    has_raise = "RAISE" in available_actions or "BET" in available_actions
    has_fold  = "FOLD"  in available_actions

    # Sem custo para continuar → sempre check
    if has_check and call_amount <= 0:
        # Decidir se aposta (value/bluff)
        if equity > 0.65 and has_raise:
            reasoning.append("Mão forte + check → Bet para value.")
            return "BET", 0.85
        if equity < 0.25 and has_raise and profile_modifier > 1.5:
            reasoning.append("Fold equity alta + equity baixa → Bluff.")
            return "BET", 0.60
        reasoning.append("Sem ação premium → Check.")
        return "CHECK", 0.80

    # Com custo: avaliar pot odds vs equity
    if has_call and call_amount > 0:
        margin = equity - pot_odd

        # Call claramente rentável
        if margin > 0.10:
            if equity > 0.60 and has_raise:
                reasoning.append(f"Equity {equity*100:.0f}% >> pot odds → RAISE para valor.")
                return "RAISE", min(0.95, 0.60 + equity * 0.4)
            reasoning.append(f"Equity {equity*100:.0f}% > pot odds {pot_odd*100:.0f}% → CALL.")
            return "CALL", min(0.90, 0.55 + margin * 2)

        # Call marginal com perfil favorável (implied odds)
        if -0.05 <= margin <= 0.10 and profile_modifier >= 1.0:
            reasoning.append(f"Call marginal (margin={margin:+.2f}) com implied odds.")
            return "CALL", 0.55

        # Fold
        if has_fold:
            reasoning.append(f"Equity {equity*100:.0f}% < pot odds {pot_odd*100:.0f}% → FOLD.")
            return "FOLD", 0.80

    # SPR baixo: all-in commitment zone
    if spr < 3 and equity > 0.50 and "ALL_IN" in available_actions:
        reasoning.append(f"SPR {spr:.1f} < 3 + equity forte → ALL IN.")
        return "ALL_IN", 0.85

    # Fallback
    reasoning.append("Fallback: sem ação clara → CHECK/FOLD.")
    return "CHECK" if has_check else "FOLD", 0.40
