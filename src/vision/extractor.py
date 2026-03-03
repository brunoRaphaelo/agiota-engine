"""
Extração de estado do jogo via OCR (Pytesseract) e template matching (OpenCV).
Transforma imagens capturadas em dados estruturados (GameState).
"""
import re
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

try:
    import pytesseract
    OCR_AVAILABLE = True
except ImportError:
    OCR_AVAILABLE = False

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

# Config do Tesseract para extração de números
TESS_NUM_CONFIG = "--psm 7 -c tessedit_char_whitelist=0123456789.$,"
TESS_TEXT_CONFIG = "--psm 7"


@dataclass
class GameState:
    """Estado completo da mesa extraído via visão computacional."""
    hero_cards: list[str] = field(default_factory=list)    # ["Ah", "Kd"]
    board: list[str] = field(default_factory=list)          # ["Jc", "Td", "2h"]
    pot: float = 0.0
    hero_stack: float = 0.0
    street: str = "PREFLOP"  # PREFLOP, FLOP, TURN, RIVER
    available_actions: list[str] = field(default_factory=list)  # ["CHECK", "RAISE", "FOLD"]

    @property
    def street_from_board(self) -> str:
        n = len(self.board)
        if n == 0: return "PREFLOP"
        if n == 3: return "FLOP"
        if n == 4: return "TURN"
        return "RIVER"

    def __post_init__(self) -> None:
        self.street = self.street_from_board


class ImagePreprocessor:
    """Pré-processa imagens para melhorar precisão do OCR."""

    @staticmethod
    def to_gray(img: np.ndarray) -> np.ndarray:
        if not CV2_AVAILABLE:
            return img
        if len(img.shape) == 3:
            return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        return img

    @staticmethod
    def threshold(gray: np.ndarray, invert: bool = False) -> np.ndarray:
        if not CV2_AVAILABLE:
            return gray
        _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return cv2.bitwise_not(thresh) if invert else thresh

    @staticmethod
    def upscale(img: np.ndarray, scale: float = 2.0) -> np.ndarray:
        if not CV2_AVAILABLE:
            return img
        h, w = img.shape[:2]
        return cv2.resize(img, (int(w * scale), int(h * scale)),
                          interpolation=cv2.INTER_CUBIC)

    @classmethod
    def prepare_for_ocr(cls, img: np.ndarray, invert: bool = False) -> np.ndarray:
        """Pipeline padrão: upscale → gray → threshold."""
        return cls.threshold(cls.to_gray(cls.upscale(img)), invert=invert)


class OCRExtractor:
    """Extrai texto e valores numéricos de imagens via Tesseract."""

    def __init__(self) -> None:
        if not OCR_AVAILABLE:
            raise RuntimeError("pytesseract não instalado: pip install pytesseract")

    def extract_number(self, img: np.ndarray) -> Optional[float]:
        """Extrai um valor monetário/numérico de uma região de imagem."""
        processed = ImagePreprocessor.prepare_for_ocr(img)
        raw = pytesseract.image_to_string(processed, config=TESS_NUM_CONFIG).strip()
        cleaned = re.sub(r"[^0-9.]", "", raw)
        try:
            return float(cleaned) if cleaned else None
        except ValueError:
            return None

    def extract_text(self, img: np.ndarray) -> str:
        """Extrai texto livre de uma região de imagem."""
        processed = ImagePreprocessor.prepare_for_ocr(img)
        return pytesseract.image_to_string(processed, config=TESS_TEXT_CONFIG).strip()

    def extract_actions(self, img: np.ndarray) -> list[str]:
        """Detecta botões de ação visíveis (CHECK, CALL, RAISE, FOLD, BET)."""
        text = self.extract_text(img).upper()
        actions = []
        for action in ["FOLD", "CHECK", "CALL", "BET", "RAISE", "ALL-IN", "ALLIN"]:
            if action in text:
                actions.append(action.replace("-", ""))
        return actions


class CardExtractor:
    """
    Reconhece cartas via template matching (OpenCV).
    Requer templates em /assets/card_templates/.
    """
    RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "T", "J", "Q", "K"]
    SUITS = ["h", "d", "c", "s"]  # hearts, diamonds, clubs, spades

    def __init__(self, templates_dir: Optional[str] = None) -> None:
        from pathlib import Path
        self.templates_dir = Path(templates_dir or
            Path(__file__).parent.parent.parent / "assets" / "card_templates")
        self._templates: dict[str, np.ndarray] = {}
        self._load_templates()

    def _load_templates(self) -> None:
        if not CV2_AVAILABLE or not self.templates_dir.exists():
            return
        for path in self.templates_dir.glob("*.png"):
            key = path.stem  # ex: "Ah", "Kd", "2c"
            self._templates[key] = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)

    def detect_cards(self, img: np.ndarray, threshold: float = 0.80) -> list[str]:
        """
        Detecta cartas em uma imagem via template matching.
        Retorna lista de cartas no formato ["Ah", "Kd"].
        """
        if not CV2_AVAILABLE or not self._templates:
            return self._ocr_fallback(img)

        gray = ImagePreprocessor.to_gray(img)
        found: list[tuple[float, str]] = []

        for card_name, template in self._templates.items():
            if template is None:
                continue
            result = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, _ = cv2.minMaxLoc(result)
            if max_val >= threshold:
                found.append((max_val, card_name))

        # Ordena por confiança, retorna as melhores
        found.sort(reverse=True)
        return [card for _, card in found]

    def _ocr_fallback(self, img: np.ndarray) -> list[str]:
        """Fallback: tenta extrair cartas via OCR quando sem templates."""
        if not OCR_AVAILABLE:
            return []
        processed = ImagePreprocessor.prepare_for_ocr(img)
        text = pytesseract.image_to_string(processed, config=TESS_TEXT_CONFIG).upper()
        cards = re.findall(r"[AKQJT2-9][HDCS]", text)
        return [c[0] + c[1].lower() for c in cards]


class GameStateExtractor:
    """
    Orquestrador principal: combina OCR e template matching
    para retornar um GameState completo a partir das capturas.
    """

    def __init__(self) -> None:
        self.ocr = OCRExtractor() if OCR_AVAILABLE else None
        self.card_extractor = CardExtractor()

    def extract(self, captures: dict[str, np.ndarray]) -> GameState:
        """
        Recebe dict de capturas (saída de ScreenCapturer.capture_all())
        e retorna GameState estruturado.
        """
        state = GameState()

        if self.ocr:
            pot = self.ocr.extract_number(captures.get("pot", np.zeros((1, 1))))
            if pot is not None:
                state.pot = pot

            stack = self.ocr.extract_number(captures.get("hero_stack", np.zeros((1, 1))))
            if stack is not None:
                state.hero_stack = stack

            state.available_actions = self.ocr.extract_actions(
                captures.get("action_buttons", np.zeros((1, 1)))
            )

        state.hero_cards = self.card_extractor.detect_cards(
            captures.get("hero_cards", np.zeros((1, 1, 3), dtype=np.uint8))
        )
        state.board = self.card_extractor.detect_cards(
            captures.get("board", np.zeros((1, 1, 3), dtype=np.uint8))
        )

        return state
