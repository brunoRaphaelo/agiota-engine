"""
AgiotaEngine — Entry point principal.
Loop de captura → extração → decisão → HUD.
"""
import time
import argparse
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

from src.database.models import init_db
from src.database.repository import list_players
from src.vision.capture import ScreenCapturer, PokerRegions
from src.vision.extractor import GameStateExtractor
from src.engine.decision import decide
from src.engine.profiler import profile_villain, PROFILE_COLORS

console = Console()


PROFILE_RICH_COLORS = {
    "TAG":             "red",
    "LAG":             "magenta",
    "ROCK":            "cyan",
    "CALLING_STATION": "yellow",
    "UNKNOWN":         "white",
}

ACTION_COLORS = {
    "FOLD":   "red",
    "CHECK":  "green",
    "CALL":   "green",
    "BET":    "yellow",
    "RAISE":  "bold yellow",
    "ALL_IN": "bold red",
}


def render_hud(decision, game_state, villain_name: str) -> None:
    """Renderiza o HUD no terminal usando rich."""
    console.clear()

    # Cabeçalho
    console.print(Panel(
        "[bold green]🃏 AGIOTA ENGINE[/bold green] — Motor de Decisão em Tempo Real",
        style="green", box=box.DOUBLE
    ))

    # Estado da Mesa
    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    table.add_row("[dim]Street[/dim]", f"[bold]{game_state.street}[/bold]")
    table.add_row("[dim]Mão[/dim]", " ".join(game_state.hero_cards) or "[dim]—[/dim]")
    table.add_row("[dim]Board[/dim]", " ".join(game_state.board) or "[dim]—[/dim]")
    table.add_row("[dim]Pote[/dim]", f"${game_state.pot:.2f}")
    table.add_row("[dim]Stack[/dim]", f"${game_state.hero_stack:.2f}")
    table.add_row("[dim]Ações[/dim]", " | ".join(game_state.available_actions) or "[dim]—[/dim]")
    console.print(Panel(table, title="[bold]Mesa[/bold]"))

    # Villain Profile
    if decision.villain_profile:
        vp = decision.villain_profile
        color = PROFILE_RICH_COLORS.get(vp.profile, "white")
        villain_table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
        villain_table.add_row("[dim]Nome[/dim]",    vp.name)
        villain_table.add_row("[dim]Perfil[/dim]",  f"[{color}]{vp.label}[/{color}]")
        villain_table.add_row("[dim]VPIP[/dim]",    f"{vp.vpip*100:.0f}%")
        villain_table.add_row("[dim]PFR[/dim]",     f"{vp.pfr*100:.0f}%")
        villain_table.add_row("[dim]AF[/dim]",      f"{vp.af:.1f}")
        villain_table.add_row("[dim]Mãos[/dim]",    f"{vp.hands_sample}")
        villain_table.add_row("[dim]Confiança[/dim]", vp.confidence)
        villain_table.add_row("[dim]Estratégia[/dim]", f"[italic]{vp.strategy_hint.split(chr(10))[0]}[/italic]")
        console.print(Panel(villain_table, title=f"[bold]Villain: {villain_name}[/bold]"))

    # Decisão Principal
    action_color = ACTION_COLORS.get(decision.action, "white")
    ev_str = f"EV: {decision.ev:+.2f}bb" if decision.ev is not None else ""
    conf_str = f"Conf: {decision.confidence*100:.0f}%"

    action_display = Text(f"⟶  {decision.action}", style=f"bold {action_color}", justify="center")

    decision_table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    if decision.equity_result:
        decision_table.add_row("[dim]Equidade[/dim]", decision.equity_result.description)
    decision_table.add_row("[dim]EV[/dim]",         ev_str)
    decision_table.add_row("[dim]Confiança[/dim]",  conf_str)
    for r in decision.reasoning:
        decision_table.add_row("", f"[dim]• {r}[/dim]")

    console.print(Panel(
        f"\n{action_display}\n\n",
        title="[bold]Decisão Sugerida[/bold]",
        style=action_color,
        box=box.HEAVY,
    ))
    console.print(Panel(decision_table, title="[dim]Raciocínio[/dim]"))


def run_demo_mode() -> None:
    """Modo demo sem captura de tela — usa dados fictícios para testar o HUD."""
    from src.engine.decision import Decision
    from src.engine.equity import EquityResult
    from src.engine.profiler import VillainProfile

    console.print("[yellow]Modo DEMO ativo — sem captura de tela[/yellow]\n")

    # Simula estado da mesa
    class FakeGameState:
        hero_cards = ["Ah", "Kh"]
        board = ["Jh", "Qh", "2c"]
        pot = 45.0
        hero_stack = 180.0
        street = "FLOP"
        available_actions = ["FOLD", "CALL", "RAISE"]

    game_state = FakeGameState()
    villain_name = "Phil_Hellmuth"

    villain = VillainProfile(
        name=villain_name,
        profile="LAG",
        label="LAG — O Maníaco",
        vpip=0.42,
        pfr=0.31,
        af=5.2,
        hands_sample=87,
        strategy_hint="TRAP com mãos fortes — deixe-o bluffar no você.",
        confidence="MEDIUM",
    )

    decision = decide(
        hero_cards=game_state.hero_cards,
        board=game_state.board,
        pot=game_state.pot,
        call_amount=15.0,
        hero_stack=game_state.hero_stack,
        villain=villain,
        available_actions=game_state.available_actions,
    )

    render_hud(decision, game_state, villain_name)


def run_live_mode(villain_name: str, interval: float = 2.0) -> None:
    """Loop de captura em tempo real."""
    init_db()
    capturer = ScreenCapturer()
    extractor = GameStateExtractor()

    console.print(f"[green]AgiotaEngine iniciado[/green] | Villain: {villain_name} | Intervalo: {interval}s")
    console.print("[dim]Ctrl+C para sair[/dim]\n")

    try:
        while True:
            captures = capturer.capture_all()
            game_state = extractor.extract(captures)
            villain = profile_villain(villain_name)

            decision = decide(
                hero_cards=game_state.hero_cards,
                board=game_state.board,
                pot=game_state.pot,
                call_amount=0.0,  # TODO: extrair da tela
                hero_stack=game_state.hero_stack,
                villain=villain,
                available_actions=game_state.available_actions,
            )

            render_hud(decision, game_state, villain_name)
            time.sleep(interval)

    except KeyboardInterrupt:
        console.print("\n[yellow]AgiotaEngine encerrado.[/yellow]")


def cmd_players() -> None:
    """Lista todos os oponentes rastreados."""
    init_db()
    players = list_players()
    if not players:
        console.print("[yellow]Nenhum jogador rastreado ainda.[/yellow]")
        return

    t = Table(title="Jogadores Rastreados", box=box.ROUNDED)
    t.add_column("Nome")
    t.add_column("Perfil")
    t.add_column("VPIP%")
    t.add_column("PFR%")
    t.add_column("AF")
    t.add_column("Mãos")

    for p in players:
        color = PROFILE_RICH_COLORS.get(p["profile"], "white")
        t.add_row(
            p["name"],
            f"[{color}]{p['profile']}[/{color}]",
            str(p["vpip_pct"]),
            str(p["pfr_pct"]),
            str(p["af"]),
            str(p["hands_dealt"]),
        )
    console.print(t)


def main() -> None:
    parser = argparse.ArgumentParser(description="AgiotaEngine — Poker Decision Engine")
    sub = parser.add_subparsers(dest="cmd")

    # Subcomandos
    sub.add_parser("demo",    help="Roda demo com dados fictícios")
    sub.add_parser("players", help="Lista jogadores rastreados")
    live = sub.add_parser("live", help="Modo captura em tempo real")
    live.add_argument("villain", help="Nome do oponente principal")
    live.add_argument("--interval", type=float, default=2.0, help="Intervalo de captura (seg)")

    args = parser.parse_args()

    if args.cmd == "demo":
        run_demo_mode()
    elif args.cmd == "players":
        cmd_players()
    elif args.cmd == "live":
        run_live_mode(args.villain, args.interval)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
