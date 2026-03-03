"""
Database schema e inicialização SQLite para o AgiotaEngine.
Rastreia estatísticas de longo prazo por oponente.
"""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent.parent / "data" / "agiota.db"


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """Cria todas as tabelas se não existirem."""
    with get_connection() as conn:
        conn.executescript("""
            -- Jogadores rastreados
            CREATE TABLE IF NOT EXISTS players (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT NOT NULL UNIQUE,
                created_at  TEXT DEFAULT (datetime('now')),
                updated_at  TEXT DEFAULT (datetime('now'))
            );

            -- Histórico de mãos por jogador (uma linha por mão observada)
            CREATE TABLE IF NOT EXISTS hands (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                player_id       INTEGER NOT NULL REFERENCES players(id),
                session_id      TEXT NOT NULL,          -- UUID da sessão
                hand_number     INTEGER NOT NULL,
                position        TEXT,                   -- UTG, MP, CO, BTN, SB, BB
                -- Pre-flop actions
                voluntarily_entered  INTEGER DEFAULT 0, -- 1 = entrou voluntariamente (VPIP)
                preflop_raised       INTEGER DEFAULT 0, -- 1 = abriu raise (PFR)
                -- Post-flop aggression
                postflop_bets    INTEGER DEFAULT 0,
                postflop_raises  INTEGER DEFAULT 0,
                postflop_calls   INTEGER DEFAULT 0,
                -- Showdown
                went_to_showdown INTEGER DEFAULT 0,
                won_at_showdown  INTEGER DEFAULT 0,
                -- Bluffs detectados (via showdown)
                bluff_detected   INTEGER DEFAULT 0,
                created_at       TEXT DEFAULT (datetime('now'))
            );

            -- Estatísticas agregadas (atualizado a cada mão)
            CREATE TABLE IF NOT EXISTS player_stats (
                player_id       INTEGER PRIMARY KEY REFERENCES players(id),
                hands_dealt     INTEGER DEFAULT 0,
                hands_vpip      INTEGER DEFAULT 0,     -- entraram voluntariamente
                hands_pfr       INTEGER DEFAULT 0,     -- raises pré-flop
                total_bets      INTEGER DEFAULT 0,     -- apostas + raises post-flop
                total_calls     INTEGER DEFAULT 0,     -- calls post-flop
                hands_to_showdown INTEGER DEFAULT 0,
                hands_won_sd    INTEGER DEFAULT 0,
                bluffs_caught   INTEGER DEFAULT 0,
                -- Perfil calculado
                profile         TEXT DEFAULT 'UNKNOWN', -- TAG, LAG, ROCK, CALLING_STATION
                updated_at      TEXT DEFAULT (datetime('now'))
            );

            -- Sessões de jogo
            CREATE TABLE IF NOT EXISTS sessions (
                id          TEXT PRIMARY KEY,           -- UUID
                table_name  TEXT,
                stakes      TEXT,                       -- ex: "NL50", "NL100"
                started_at  TEXT DEFAULT (datetime('now')),
                ended_at    TEXT,
                hands_count INTEGER DEFAULT 0,
                profit_bb   REAL DEFAULT 0.0            -- profit em big blinds
            );

            -- Triggers para manter updated_at
            CREATE TRIGGER IF NOT EXISTS players_updated
                AFTER UPDATE ON players
                BEGIN
                    UPDATE players SET updated_at = datetime('now') WHERE id = NEW.id;
                END;

            CREATE TRIGGER IF NOT EXISTS player_stats_updated
                AFTER UPDATE ON player_stats
                BEGIN
                    UPDATE player_stats SET updated_at = datetime('now')
                    WHERE player_id = NEW.player_id;
                END;
        """)
    print(f"[DB] Banco inicializado em: {DB_PATH}")


if __name__ == "__main__":
    init_db()
