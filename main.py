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
from src.database.hand_tracker import HandTracker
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


def render_hud(
    decision,
    game_state,
    villain_name: str,
    all_villains: list[str] | None = None,
    trackers: dict | None = None,
) -> None:
    """Renderiza o HUD no terminal usando rich."""
    console.clear()

    # Cabeçalho
    console.print(Panel(
        "[bold green]AGIOTA ENGINE[/bold green] — Motor de Decisão em Tempo Real",
        style="green", box=box.DOUBLE
    ))

    # Estado da Mesa
    hand_str  = " ".join(game_state.hero_cards) or "[dim]—[/dim]"
    board_str = " ".join(game_state.board) or "[dim]—[/dim]"
    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    table.add_row("[dim]Street[/dim]", f"[bold]{game_state.street}[/bold]")
    table.add_row("[dim]Mão[/dim]",    hand_str)
    table.add_row("[dim]Board[/dim]",  board_str)
    table.add_row("[dim]Pote[/dim]",   f"{game_state.pot:.0f}")
    table.add_row("[dim]Stack[/dim]",  f"{game_state.hero_stack:.0f}")
    table.add_row("[dim]Call[/dim]",   f"{game_state.call_amount:.0f}" if game_state.call_amount else "[dim]—[/dim]")
    table.add_row("[dim]Raise[/dim]",  f"{game_state.raise_amount:.0f}" if game_state.raise_amount else "[dim]—[/dim]")
    table.add_row("[dim]Ações[/dim]",  " | ".join(game_state.available_actions) or "[dim]—[/dim]")
    console.print(Panel(table, title="[bold]Mesa[/bold]"))

    # Villain primário — perfil detalhado
    if decision.villain_profile:
        vp = decision.villain_profile
        color = PROFILE_RICH_COLORS.get(vp.profile, "white")
        vt = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
        vt.add_row("[dim]Perfil[/dim]",     f"[{color}]{vp.label}[/{color}]")
        vt.add_row("[dim]VPIP/PFR/AF[/dim]", f"{vp.vpip*100:.0f}% / {vp.pfr*100:.0f}% / {vp.af:.1f}")
        vt.add_row("[dim]Mãos[/dim]",       f"{vp.hands_sample} [{vp.confidence}]")
        vt.add_row("[dim]Estratégia[/dim]", f"[italic]{vp.strategy_hint.split(chr(10))[0]}[/italic]")
        console.print(Panel(vt, title=f"[bold]Villain: {villain_name}[/bold]"))

    # Multi-villain: tabela resumida (usa cache de stats, sem DB query aqui)
    if all_villains and len(all_villains) > 1 and trackers:
        mv = Table(box=box.SIMPLE, show_header=True, padding=(0, 1))
        mv.add_column("Villain", style="bold")
        mv.add_column("Perfil")
        mv.add_column("VPIP")
        mv.add_column("PFR")
        mv.add_column("AF")
        mv.add_column("Mãos")
        for name in all_villains:
            vp = trackers.get(name) if isinstance(trackers, dict) and hasattr(next(iter(trackers.values()), None), "profile") else None
            # trackers aqui é o stats_cache (dict de VillainProfile)
            vp = trackers.get(name) if isinstance(trackers, dict) else None
            if vp and hasattr(vp, "profile"):
                c = PROFILE_RICH_COLORS.get(vp.profile, "white")
                mv.add_row(
                    name,
                    f"[{c}]{vp.profile}[/{c}]",
                    f"{vp.vpip*100:.0f}%",
                    f"{vp.pfr*100:.0f}%",
                    f"{vp.af:.1f}",
                    str(vp.hands_sample),
                )
            else:
                mv.add_row(name, "[dim]NOVO[/dim]", "—", "—", "—", "0")
        console.print(mv)

    # Decisão
    action_color = ACTION_COLORS.get(decision.action, "white")
    ev_str   = f"EV: {decision.ev:+.2f}bb" if decision.ev is not None else ""
    conf_str = f"Conf: {decision.confidence*100:.0f}%"
    action_display = Text(f"  {decision.action}  ", style=f"bold {action_color}", justify="center")

    dt = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    if decision.equity_result:
        dt.add_row("[dim]Equidade[/dim]", decision.equity_result.description)
    dt.add_row("[dim]EV[/dim]",        ev_str)
    dt.add_row("[dim]Conf[/dim]",      conf_str)
    for r in decision.reasoning[:4]:   # limita linhas no HUD
        dt.add_row("", f"[dim]• {r}[/dim]")

    console.print(Panel(f"\n{action_display}\n", title="[bold]Decisão Sugerida[/bold]",
                        style=action_color, box=box.HEAVY))
    console.print(Panel(dt, title="[dim]Raciocínio[/dim]"))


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


def run_live_mode(villain_names: list[str], interval: float = 2.0) -> None:
    """Loop de captura em tempo real com multi-villain tracking."""
    import threading

    init_db()
    capturer  = ScreenCapturer()
    extractor = GameStateExtractor()
    trackers  = {name: HandTracker(name) for name in villain_names}
    primary   = villain_names[0]

    # Cache de stats (atualiza a cada 10 ciclos, não a cada frame)
    stats_cache: dict = {}
    stats_cycle = 0
    STATS_REFRESH_EVERY = 10

    # Background capture: enquanto processamos o frame N, o frame N+1 já está sendo capturado
    _next_captures: dict = {}
    _capture_ready = threading.Event()
    _stop = threading.Event()

    def _capture_loop() -> None:
        while not _stop.is_set():
            try:
                _next_captures.update(capturer.capture_all())
                _capture_ready.set()
            except Exception:
                pass
            time.sleep(0.05)  # capture as fast as gnome-screenshot allows (~1.3s/frame)

    capture_thread = threading.Thread(target=_capture_loop, daemon=True)
    capture_thread.start()

    console.print(f"[green]AgiotaEngine iniciado[/green] | Villains: {', '.join(villain_names)}")
    console.print("[dim]Ctrl+C para sair[/dim]\n")

    try:
        while True:
            # Aguarda próximo frame (timeout generoso para não travar)
            _capture_ready.wait(timeout=interval + 2)
            _capture_ready.clear()
            captures = dict(_next_captures)

            if not captures:
                time.sleep(0.1)
                continue

            t_ocr = time.monotonic()

            # OCR + extração de estado
            game_state = extractor.extract(captures)

            # HandTrackers
            for tracker in trackers.values():
                tracker.update(game_state)

            # Stats cache — evita DB query a cada frame
            stats_cycle += 1
            if stats_cycle % STATS_REFRESH_EVERY == 1:
                for name in villain_names:
                    stats_cache[name] = profile_villain(name)

            villain = stats_cache.get(primary) or profile_villain(primary)

            decision = decide(
                hero_cards=game_state.hero_cards,
                board=game_state.board,
                pot=game_state.pot,
                call_amount=game_state.call_amount,
                hero_stack=game_state.hero_stack,
                villain=villain,
                available_actions=game_state.available_actions,
            )

            ocr_ms = (time.monotonic() - t_ocr) * 1000
            render_hud(decision, game_state, primary, villain_names, stats_cache)
            console.print(f"[dim]OCR: {ocr_ms:.0f}ms[/dim]")

            # Pausa pós-render: HUD fica visível por `interval` segundos completos
            time.sleep(interval)

    except KeyboardInterrupt:
        _stop.set()
        summary = trackers[primary].get_summary()
        console.print(f"\n[yellow]Encerrado.[/yellow] Mãos: {summary['hands_played']}")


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
    live.add_argument("villains", nargs="+", help="Nomes dos oponentes (ex: Emicale JolaM tomajk)")
    live.add_argument("--interval", type=float, default=2.0, help="Intervalo de captura (seg)")

    args = parser.parse_args()

    if args.cmd == "demo":
        run_demo_mode()
    elif args.cmd == "players":
        cmd_players()
    elif args.cmd == "live":
        run_live_mode(args.villains, args.interval)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
