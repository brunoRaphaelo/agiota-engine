"""
Máquina de estados para rastreamento automático de mãos.
Detecta início/fim de mão e registra stats dos jogadores no DB.

Estados:
  WAITING  → aguardando nova mão (pot ≈ 0, sem ações)
  ACTIVE   → mão em progresso
  SHOWDOWN → mão chegou ao showdown
"""
import uuid
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from ..vision.extractor import GameState
from .repository import get_or_create_player, record_hand


class HandState(Enum):
    WAITING  = "waiting"
    ACTIVE   = "active"
    SHOWDOWN = "showdown"


@dataclass
class PlayerHandData:
    """Dados acumulados de um jogador durante a mão atual."""
    name: str
    voluntarily_entered: bool = False
    preflop_raised: bool = False
    postflop_bets: int = 0
    postflop_raises: int = 0
    postflop_calls: int = 0
    went_to_showdown: bool = False
    last_actions: list[str] = field(default_factory=list)


class HandTracker:
    """
    Rastreia o ciclo de vida das mãos e registra automaticamente no DB.

    Uso no loop live:
        tracker = HandTracker(session_id, villain_name)
        while True:
            state = extractor.extract(captures)
            tracker.update(state)
    """

    # Thresholds para detecção de eventos
    NEW_HAND_POT_THRESHOLD = 5.0     # pot abaixo disso → possível nova mão
    MIN_POT_FOR_ACTIVE = 2.0         # pot acima disso → mão começou
    IDLE_TIMEOUT_SECS = 30.0         # sem mudança de state → hand provavelmente terminou

    def __init__(self, villain_name: str, session_id: Optional[str] = None) -> None:
        self.villain_name = villain_name
        self.session_id = session_id or str(uuid.uuid4())
        self.hand_number = 0

        self._state = HandState.WAITING
        self._hand_data: Optional[PlayerHandData] = None
        self._prev_game_state: Optional[GameState] = None
        self._prev_board_len: int = 0
        self._last_change_ts: float = time.time()
        self._last_pot: float = 0.0

        print(f"[HandTracker] Session: {self.session_id} | Villain: {villain_name}")

    @property
    def state(self) -> HandState:
        return self._state

    def update(self, game_state: GameState) -> None:
        """
        Recebe o GameState atual e atualiza a máquina de estados.
        Chama record_hand() automaticamente quando uma mão termina.
        """
        if self._state == HandState.WAITING:
            self._check_new_hand(game_state)

        elif self._state == HandState.ACTIVE:
            self._track_active_hand(game_state)
            self._check_hand_end(game_state)

        self._prev_game_state = game_state

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------

    def _check_new_hand(self, state: GameState) -> None:
        """Detecta início de nova mão pelo aparecimento de pot e ações."""
        pot_appeared = state.pot >= self.MIN_POT_FOR_ACTIVE
        has_actions  = len(state.available_actions) > 0
        cards_dealt  = len(state.hero_cards) > 0

        if pot_appeared or (has_actions and cards_dealt):
            self._start_hand(state)

    def _start_hand(self, state: GameState) -> None:
        self.hand_number += 1
        self._state = HandState.ACTIVE
        self._hand_data = PlayerHandData(name=self.villain_name)
        self._prev_board_len = len(state.board)
        self._last_change_ts = time.time()
        self._last_pot = state.pot
        print(f"\n[HandTracker] ▶ NOVA MÃO #{self.hand_number} | Pot inicial: {state.pot}")

    def _track_active_hand(self, state: GameState) -> None:
        """Atualiza dados da mão com base nas ações disponíveis e mudanças de estado."""
        if self._hand_data is None:
            return

        actions = [a.upper() for a in state.available_actions]

        # Detecta entradas voluntárias (CALL ou BET/RAISE disponível foi usado)
        if state.call_amount > 0 and "CALL" in actions:
            # Villain está no pot (nós temos opção de call = alguém apostou)
            self._hand_data.voluntarily_entered = True

        # Detecta mudança de rua (novo card no board)
        board_len = len(state.board)
        if board_len > self._prev_board_len:
            street = state.street
            print(f"[HandTracker]   → {street} | Board: {' '.join(state.board)}")
            self._prev_board_len = board_len
            self._last_change_ts = time.time()

        # Detecta mudança de pot (aposta feita)
        if state.pot > self._last_pot + 1:
            self._last_change_ts = time.time()
            self._last_pot = state.pot

    def _check_hand_end(self, state: GameState) -> None:
        """Detecta fim de mão: pot zerou (reset) ou timeout de inatividade."""
        pot_reset = (
            self._last_pot > self.NEW_HAND_POT_THRESHOLD and
            state.pot < self.NEW_HAND_POT_THRESHOLD
        )
        timed_out = (time.time() - self._last_change_ts) > self.IDLE_TIMEOUT_SECS
        no_actions = len(state.available_actions) == 0

        if pot_reset or (timed_out and no_actions):
            reason = "pot zerou" if pot_reset else "timeout de inatividade"
            self._end_hand(state, reason)

    def _end_hand(self, state: GameState, reason: str) -> None:
        """Finaliza a mão e registra no banco."""
        if self._hand_data is None:
            return

        print(f"[HandTracker] ■ MÃO #{self.hand_number} encerrada ({reason})")
        self._save_hand()
        self._state = HandState.WAITING
        self._hand_data = None
        self._last_pot = 0.0

    def _save_hand(self) -> None:
        """Persiste os dados da mão no banco de dados."""
        if self._hand_data is None:
            return

        try:
            player_id = get_or_create_player(self._hand_data.name)
            record_hand(
                player_id=player_id,
                session_id=self.session_id,
                hand_number=self.hand_number,
                position=None,
                voluntarily_entered=self._hand_data.voluntarily_entered,
                preflop_raised=self._hand_data.preflop_raised,
                postflop_bets=self._hand_data.postflop_bets,
                postflop_raises=self._hand_data.postflop_raises,
                postflop_calls=self._hand_data.postflop_calls,
                went_to_showdown=self._hand_data.went_to_showdown,
            )
            print(f"[HandTracker]   ✓ Registrado no DB | VPIP={self._hand_data.voluntarily_entered}")
        except Exception as e:
            print(f"[HandTracker]   ✗ Erro ao salvar: {e}")

    def get_summary(self) -> dict:
        """Retorna resumo da sessão atual."""
        return {
            "session_id":   self.session_id,
            "villain":      self.villain_name,
            "hands_played": self.hand_number,
            "current_state": self._state.value,
        }
