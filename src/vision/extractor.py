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
    call_amount: float = 0.0                                # valor do CALL atual
    raise_amount: float = 0.0                               # valor do RAISE TO atual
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

    @staticmethod
    def clahe(gray: np.ndarray) -> np.ndarray:
        """Contrast Limited Adaptive Histogram Equalization — melhora contraste local."""
        if not CV2_AVAILABLE:
            return gray
        enhancer = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(4, 4))
        return enhancer.apply(gray)

    @staticmethod
    def is_dark_background(gray: np.ndarray) -> bool:
        """Retorna True se o fundo predominante for escuro (texto claro)."""
        return float(np.mean(gray)) < 128

    @classmethod
    def prepare_for_ocr(cls, img: np.ndarray, invert: bool = False) -> np.ndarray:
        """Pipeline padrão: upscale → gray → threshold."""
        return cls.threshold(cls.to_gray(cls.upscale(img)), invert=invert)

    @classmethod
    def prepare_number_region(cls, img: np.ndarray) -> np.ndarray:
        """
        Pipeline especializado para regiões com números em UI de poker:
        - Detecta fundo escuro (texto claro) automaticamente
        - Aplica CLAHE para boostar contraste
        - Recorta metade inferior (onde o número fica, abaixo do label)
        - Upscale 3x + threshold
        """
        gray = cls.to_gray(img)

        # Recorta metade inferior — ignora labels como "POT", "AgiOta"
        h = gray.shape[0]
        gray = gray[h // 2:, :]

        # Upscale primeiro para CLAHE funcionar melhor
        gray = cls.upscale(gray, scale=3.0)

        # Boost de contraste
        gray = cls.clahe(gray)

        # Inverte se fundo escuro (texto claro → texto escuro para OCR)
        dark_bg = cls.is_dark_background(gray)
        _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        if dark_bg:
            thresh = cv2.bitwise_not(thresh)

        # Remove bordas arredondadas (pílula preta) com erosão leve
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
        thresh = cv2.erode(thresh, kernel, iterations=1)

        return thresh


class OCRExtractor:
    """Extrai texto e valores numéricos de imagens via Tesseract."""

    def __init__(self) -> None:
        if not OCR_AVAILABLE:
            raise RuntimeError("pytesseract não instalado: pip install pytesseract")

    def extract_number(self, img: np.ndarray) -> Optional[float]:
        """
        Extrai valor numérico de região de UI de poker.
        Coleta candidatos de todos os pipelines e retorna o mais razoável.
        """
        # 2 pipelines × 2 configs = 4 chamadas máx (era 3×3=9)
        configs = [
            "--psm 8 -c tessedit_char_whitelist=0123456789.",
            "--psm 7 -c tessedit_char_whitelist=0123456789.",
        ]
        candidates: list[float] = []

        for processed in [
            ImagePreprocessor.prepare_number_region(img),
            ImagePreprocessor.prepare_for_ocr(img, invert=True),
        ]:
            for cfg in configs:
                raw = pytesseract.image_to_string(processed, config=cfg).strip()
                cleaned = re.sub(r"[^0-9.]", "", raw)
                if cleaned:
                    try:
                        val = float(cleaned)
                        if val > 0:
                            candidates.append(val)
                    except ValueError:
                        pass

        if not candidates:
            return None

        # Prefere o valor mais alto com pelo menos 2 dígitos (evita leituras parciais)
        multi_digit = [v for v in candidates if v >= 10]
        if multi_digit:
            # Retorna o valor mais frequente entre os multi-dígitos
            from collections import Counter
            return Counter(multi_digit).most_common(1)[0][0]

        return max(candidates)

    def extract_text(self, img: np.ndarray) -> str:
        """Extrai texto livre de uma região de imagem (modo rápido — 1 chamada)."""
        processed = ImagePreprocessor.prepare_number_region(img)
        return pytesseract.image_to_string(processed, config=TESS_TEXT_CONFIG).strip()

    def extract_actions(self, img: np.ndarray) -> list[str]:
        """Detecta botões de ação visíveis (CHECK, CALL, RAISE, FOLD, BET)."""
        return self._parse_actions_from_text(self._ocr_action_region(img))

    def _parse_actions_from_text(self, combined: str) -> list[str]:
        # Normaliza variações de ALL-IN antes de checar
        text = combined.replace("ALL IN", "ALL_IN").replace("ALL-IN", "ALL_IN").replace("ALLIN", "ALL_IN")
        actions = []
        for action in ["FOLD", "CHECK", "CALL", "BET", "RAISE", "ALL_IN"]:
            if action in text:
                actions.append(action)
        return actions

    def extract_call_amount(self, img: np.ndarray) -> float:
        """
        Extrai o valor do CALL dos botões de ação.
        Replay Poker: 'FOLD CALL RAISE TO' na linha de cima, valores na linha de baixo.
        Também tenta padrão inline: 'CALL 12'.
        """
        combined = self._ocr_action_region(img)
        return self._parse_button_amount(combined, button_index=1)  # CALL é o 2º botão

    def extract_raise_amount(self, img: np.ndarray) -> float:
        """Extrai o valor do RAISE TO dos botões de ação."""
        combined = self._ocr_action_region(img)
        return self._parse_button_amount(combined, button_index=2)  # RAISE é o 3º botão

    def _parse_button_amount(self, combined: str, button_index: int) -> float:
        """
        Estratégia 1: CALL/RAISE seguido de número na mesma linha.
        Estratégia 2: linha 'FOLD CALL RAISE TO' → próxima linha com os valores.
        """
        # Estratégia 1 — inline (ex: "CALL 12" ou "CALL\n12")
        inline_patterns = {
            1: [r"CALL[\s\n]+(\d[\d,\.]*)", r"CALL\s*(\d+)"],
            2: [r"RAISE\s*TO[\s\n]+(\d[\d,\.]*)", r"RAISE[\s\n]+(\d[\d,\.]*)"],
        }
        for pattern in inline_patterns.get(button_index, []):
            match = re.search(pattern, combined)
            if match:
                raw = match.group(1).replace(",", "")
                try:
                    val = float(raw)
                    if val > 0:
                        return val
                except ValueError:
                    pass

        # Estratégia 2 — linha separada (Replay Poker: "FOLD CALL RAISE TO\n1 4")
        # Encontra linha com FOLD+CALL+RAISE e lê a próxima linha com números
        lines = [ln.strip() for ln in combined.split("\n") if ln.strip()]
        for i, line in enumerate(lines):
            if "FOLD" in line and "CALL" in line and "RAISE" in line:
                # A próxima linha não-vazia contém os valores
                for next_line in lines[i + 1:]:
                    nums = re.findall(r"\d+", next_line)
                    # nums[0] = call amount, nums[1] = raise amount
                    # (FOLD não tem valor numérico próprio)
                    target_idx = button_index - 1  # CALL→0, RAISE→1
                    if len(nums) > target_idx:
                        try:
                            return float(nums[target_idx])
                        except ValueError:
                            pass
                break

        return 0.0

    def _ocr_action_region(self, img: np.ndarray) -> str:
        """
        OCR da região de botões — versão otimizada.
        Usa apenas os 2 modos mais eficazes para reduzir chamadas Tesseract.
        """
        combined = ""
        # Normal + block = suficiente para detectar FOLD/CALL/RAISE TO + valores
        for invert, psm in [(False, "--psm 6"), (True, "--psm 11")]:
            processed = ImagePreprocessor.prepare_for_ocr(img, invert=invert)
            combined += " " + pytesseract.image_to_string(processed, config=psm).upper()
        return combined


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
    Orquestrador principal: combina OCR + CardOCR + template matching
    para retornar um GameState completo a partir das capturas.
    """

    def __init__(self) -> None:
        self.ocr = OCRExtractor() if OCR_AVAILABLE else None
        self.card_extractor = CardExtractor()

        # CardOCR: extração por canto + cor (sem templates)
        try:
            from .card_ocr import CardOCR
            self.card_ocr = CardOCR()
        except ImportError:
            self.card_ocr = None

        # Cache de resultados por hash de imagem — evita re-OCR em frames estáticos
        self._cache: dict[str, tuple[int, object]] = {}  # região → (hash, valor)

    def _region_changed(self, key: str, img: np.ndarray, threshold: int = 8) -> bool:
        """Retorna True se a região mudou significativamente desde o último frame."""
        current_hash = hash(img.tobytes()[::threshold])  # amostra para rapidez
        prev = self._cache.get(key)
        if prev and prev[0] == current_hash:
            return False
        self._cache[key] = (current_hash, None)
        return True

    def _get_cached(self, key: str) -> object:
        entry = self._cache.get(key)
        return entry[1] if entry else None

    def _set_cached(self, key: str, img: np.ndarray, value: object, threshold: int = 8) -> None:
        current_hash = hash(img.tobytes()[::threshold])
        self._cache[key] = (current_hash, value)

    def extract(self, captures: dict[str, np.ndarray]) -> GameState:
        """
        Recebe dict de capturas (saída de ScreenCapturer.capture_all())
        e retorna GameState estruturado.
        """
        state = GameState()

        if self.ocr:
            action_img  = captures.get("action_buttons", np.zeros((1, 1)))
            pot_img     = captures.get("pot",        np.zeros((1, 1)))
            stack_img   = captures.get("hero_stack", np.zeros((1, 1)))

            # Pot — só re-OCR se a imagem mudou
            if self._region_changed("pot", pot_img):
                val = self.ocr.extract_number(pot_img)
                self._set_cached("pot", pot_img, val)
            else:
                val = self._get_cached("pot")
            if val is not None:
                state.pot = val

            # Stack
            if self._region_changed("stack", stack_img):
                val = self.ocr.extract_number(stack_img)
                self._set_cached("stack", stack_img, val)
            else:
                val = self._get_cached("stack")
            if val is not None:
                state.hero_stack = val

            # Botões — OCR uma vez, reutilizado por actions + amounts
            if self._region_changed("actions", action_img):
                action_text = self.ocr._ocr_action_region(action_img)
                actions     = self.ocr._parse_actions_from_text(action_text)
                call_amt    = self.ocr._parse_button_amount(action_text, button_index=1)
                raise_amt   = self.ocr._parse_button_amount(action_text, button_index=2)
                if call_amt == 0.0 and "CALL" in actions:
                    call_amt = self._extract_amount_from_strip(action_img, slot=1)
                if raise_amt == 0.0 and "RAISE" in actions:
                    raise_amt = self._extract_amount_from_strip(action_img, slot=2)
                self._set_cached("actions", action_img, (actions, call_amt, raise_amt))
            else:
                cached = self._get_cached("actions")
                actions, call_amt, raise_amt = cached if cached else ([], 0.0, 0.0)

            state.available_actions = actions
            state.call_amount       = call_amt
            state.raise_amount      = raise_amt

        # Cartas: template matching → CardOCR fallback
        hero_img  = captures.get("hero_cards", np.zeros((1, 1, 3), dtype=np.uint8))
        board_img = captures.get("board",      np.zeros((1, 1, 3), dtype=np.uint8))

        state.hero_cards = self.card_extractor.detect_cards(hero_img)
        if not state.hero_cards and self.card_ocr:
            state.hero_cards = self.card_ocr.extract_cards(hero_img, n_cards=2)

        state.board = self.card_extractor.detect_cards(board_img)
        if not state.board and self.card_ocr:
            n = self.card_ocr.auto_detect_n_cards(board_img, max_cards=5)
            if n > 0:
                state.board = self.card_ocr.extract_cards(board_img, n_cards=n)

        return state

    def _extract_amount_from_strip(self, action_img: np.ndarray, slot: int) -> float:
        """
        Extrai valor do botão de CALL (slot=1) ou RAISE (slot=2)
        focando no strip inferior dos botões onde os valores são exibidos.
        """
        if not CV2_AVAILABLE or not OCR_AVAILABLE:
            return 0.0

        h, w = action_img.shape[:2]
        # Pega os 35% inferiores da região (onde ficam os valores dos botões)
        strip = action_img[int(h * 0.65):, :]

        # Upscale agressivo para melhorar leitura de números pequenos
        up = cv2.resize(strip, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
        gray = cv2.cvtColor(up, cv2.COLOR_BGR2GRAY)

        # Threshold adaptativo (funciona melhor para texto em botões coloridos)
        thresh = cv2.adaptiveThreshold(
            gray, 255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY_INV, 15, 4
        )

        config = "--psm 7 -c tessedit_char_whitelist=0123456789 "
        raw = pytesseract.image_to_string(thresh, config=config).strip()

        # Extrai todos os números e retorna o do slot correto
        # slot=1 → CALL (2º botão, 1º número), slot=2 → RAISE (3º botão, 2º número)
        nums = re.findall(r"\d+", raw)
        target_idx = slot - 1   # CALL=0, RAISE=1
        if len(nums) > target_idx:
            try:
                return float(nums[target_idx])
            except ValueError:
                pass
        return 0.0
