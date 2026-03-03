"""
CRUD de jogadores e atualização de estatísticas.
"""
import sqlite3
from dataclasses import dataclass
from typing import Optional
from .models import get_connection


@dataclass
class PlayerStats:
    player_id: int
    name: str
    hands_dealt: int
    vpip: float       # 0.0 a 1.0
    pfr: float        # 0.0 a 1.0
    af: float         # Aggression Factor
    wtsd: float       # Went To Showdown
    bluffs_caught: int
    profile: str      # TAG, LAG, ROCK, CALLING_STATION, UNKNOWN


def get_or_create_player(name: str) -> int:
    """Retorna o ID do jogador, criando-o se não existir."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM players WHERE name = ?", (name,)
        ).fetchone()
        if row:
            return row["id"]

        cur = conn.execute("INSERT INTO players (name) VALUES (?)", (name,))
        player_id = cur.lastrowid
        conn.execute(
            "INSERT INTO player_stats (player_id) VALUES (?)", (player_id,)
        )
        return player_id


def record_hand(
    player_id: int,
    session_id: str,
    hand_number: int,
    position: Optional[str],
    voluntarily_entered: bool,
    preflop_raised: bool,
    postflop_bets: int = 0,
    postflop_raises: int = 0,
    postflop_calls: int = 0,
    went_to_showdown: bool = False,
    won_at_showdown: bool = False,
    bluff_detected: bool = False,
) -> None:
    """Registra uma mão e recalcula as estatísticas do jogador."""
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO hands (
                player_id, session_id, hand_number, position,
                voluntarily_entered, preflop_raised,
                postflop_bets, postflop_raises, postflop_calls,
                went_to_showdown, won_at_showdown, bluff_detected
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            player_id, session_id, hand_number, position,
            int(voluntarily_entered), int(preflop_raised),
            postflop_bets, postflop_raises, postflop_calls,
            int(went_to_showdown), int(won_at_showdown), int(bluff_detected),
        ))

        # Atualiza stats agregadas
        conn.execute("""
            UPDATE player_stats SET
                hands_dealt       = hands_dealt + 1,
                hands_vpip        = hands_vpip + ?,
                hands_pfr         = hands_pfr + ?,
                total_bets        = total_bets + ? + ?,
                total_calls       = total_calls + ?,
                hands_to_showdown = hands_to_showdown + ?,
                hands_won_sd      = hands_won_sd + ?,
                bluffs_caught     = bluffs_caught + ?
            WHERE player_id = ?
        """, (
            int(voluntarily_entered), int(preflop_raised),
            postflop_bets, postflop_raises, postflop_calls,
            int(went_to_showdown), int(won_at_showdown),
            int(bluff_detected), player_id,
        ))

        _update_profile(conn, player_id)


def _update_profile(conn: sqlite3.Connection, player_id: int) -> None:
    """Reclassifica o perfil psicanalítico do jogador."""
    row = conn.execute(
        "SELECT * FROM player_stats WHERE player_id = ?", (player_id,)
    ).fetchone()

    if not row or row["hands_dealt"] < 20:
        return  # Amostra insuficiente

    hands = row["hands_dealt"]
    vpip = row["hands_vpip"] / hands
    pfr  = row["hands_pfr"] / hands
    af_denom = row["total_calls"] or 1
    af   = row["total_bets"] / af_denom

    # Classificação nos 4 quadrantes
    is_loose = vpip > 0.30
    is_aggressive = af > 2.0

    if not is_loose and is_aggressive:
        profile = "TAG"
    elif is_loose and is_aggressive:
        profile = "LAG"
    elif not is_loose and not is_aggressive:
        profile = "ROCK"
    else:
        profile = "CALLING_STATION"

    conn.execute(
        "UPDATE player_stats SET profile = ? WHERE player_id = ?",
        (profile, player_id),
    )


def get_player_stats(name: str) -> Optional[PlayerStats]:
    """Retorna estatísticas completas de um jogador pelo nome."""
    with get_connection() as conn:
        row = conn.execute("""
            SELECT p.id, p.name, ps.*
            FROM players p
            JOIN player_stats ps ON ps.player_id = p.id
            WHERE p.name = ?
        """, (name,)).fetchone()

        if not row:
            return None

        hands = row["hands_dealt"] or 1
        af_denom = row["total_calls"] or 1

        return PlayerStats(
            player_id=row["player_id"],
            name=row["name"],
            hands_dealt=row["hands_dealt"],
            vpip=row["hands_vpip"] / hands,
            pfr=row["hands_pfr"] / hands,
            af=row["total_bets"] / af_denom,
            wtsd=row["hands_to_showdown"] / hands,
            bluffs_caught=row["bluffs_caught"],
            profile=row["profile"],
        )


def list_players() -> list[dict]:
    """Lista todos os jogadores com stats resumidas."""
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT p.name, ps.hands_dealt, ps.profile,
                   ROUND(CAST(ps.hands_vpip AS REAL) / MAX(ps.hands_dealt, 1) * 100, 1) AS vpip_pct,
                   ROUND(CAST(ps.hands_pfr AS REAL)  / MAX(ps.hands_dealt, 1) * 100, 1) AS pfr_pct,
                   ROUND(CAST(ps.total_bets AS REAL)  / MAX(ps.total_calls, 1), 2) AS af
            FROM players p
            JOIN player_stats ps ON ps.player_id = p.id
            ORDER BY ps.hands_dealt DESC
        """).fetchall()
        return [dict(r) for r in rows]
