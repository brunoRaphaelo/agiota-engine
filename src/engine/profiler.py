"""
Classificação psicanalítica de oponentes nos 4 quadrantes.
Combina stats de banco com análise contextual da mão atual.
"""
from dataclasses import dataclass
from typing import Optional

from ..database.repository import PlayerStats, get_player_stats


PROFILE_LABELS = {
    "TAG":             "TAG — O Tubarão",
    "LAG":             "LAG — O Maníaco",
    "ROCK":            "Rock — O Conservador",
    "CALLING_STATION": "Calling Station — O Curioso",
    "UNKNOWN":         "Desconhecido",
}

PROFILE_COLORS = {
    "TAG":             "red",
    "LAG":             "magenta",
    "ROCK":            "blue",
    "CALLING_STATION": "yellow",
    "UNKNOWN":         "white",
}

PROFILE_STRATEGY = {
    "TAG": (
        "Não force fold equity — ranges dele são fortes quando aposta.\n"
        "Pague draws com equity suficiente. Fold mãos marginais.\n"
        "3-bet light apenas em position com blockers."
    ),
    "LAG": (
        "TRAP com mãos fortes — deixe-o bluffar no você.\n"
        "Não tente bluffar de volta (ele não folda).\n"
        "Value bet maior: paga frequentemente com mãos fracas."
    ),
    "ROCK": (
        "Bluffar livremente — fold equity máxima.\n"
        "Quando ele aposta/raisa: FOLD tudo exceto nuts.\n"
        "Roube cegamente e steal pots não contestados."
    ),
    "CALLING_STATION": (
        "Value bet ENORME com todas as mãos fortes.\n"
        "NUNCA bluffar — ele paga.\n"
        "Aposta de valor em 3 ruas com top pair+."
    ),
    "UNKNOWN": (
        "Dados insuficientes. Jogue ABC poker.\n"
        "Observe padrões: aposta/check, showdowns, reações."
    ),
}


@dataclass
class VillainProfile:
    name: str
    profile: str
    label: str
    vpip: float
    pfr: float
    af: float
    hands_sample: int
    strategy_hint: str
    confidence: str  # "HIGH", "MEDIUM", "LOW"


def profile_villain(name: str) -> VillainProfile:
    """Busca e retorna o perfil completo de um oponente."""
    stats = get_player_stats(name)

    if stats is None or stats.hands_dealt < 10:
        return VillainProfile(
            name=name,
            profile="UNKNOWN",
            label=PROFILE_LABELS["UNKNOWN"],
            vpip=0.0,
            pfr=0.0,
            af=0.0,
            hands_sample=stats.hands_dealt if stats else 0,
            strategy_hint=PROFILE_STRATEGY["UNKNOWN"],
            confidence="LOW",
        )

    confidence = "HIGH" if stats.hands_dealt >= 100 else \
                 "MEDIUM" if stats.hands_dealt >= 30 else "LOW"

    return VillainProfile(
        name=name,
        profile=stats.profile,
        label=PROFILE_LABELS.get(stats.profile, stats.profile),
        vpip=stats.vpip,
        pfr=stats.pfr,
        af=stats.af,
        hands_sample=stats.hands_dealt,
        strategy_hint=PROFILE_STRATEGY.get(stats.profile, ""),
        confidence=confidence,
    )


def describe_stats(vpip: float, pfr: float, af: float) -> str:
    """Gera descrição textual das stats para o HUD."""
    vpip_desc = "Loose" if vpip > 0.30 else "Tight"
    agg_desc  = "Agressivo" if af > 2.0 else "Passivo"
    pfr_desc  = f"PFR {pfr*100:.0f}%"
    return f"{vpip_desc}/{agg_desc} | {pfr_desc} | AF {af:.1f}"
