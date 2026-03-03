"""
Extração de cartas via OCR de canto + detecção de naipe por cor HSV.
Funciona sem templates para clientes com cards de fundo branco/claro (ex: Replay Poker).

Fluxo por carta:
  1. Isola o canto superior esquerdo (~25% da carta) → OCR do rank (A,2-9,T,J,Q,K)
  2. Analisa o centro da carta → cor dominante não-branca → família do naipe
  3. Distingue ♥/♦ e ♣/♠ pela forma do símbolo via contorno do pixel vermelho/preto
"""
import re
from typing import Optional

import numpy as np

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

try:
    import pytesseract
    OCR_AVAILABLE = True
except ImportError:
    OCR_AVAILABLE = False

# Mapeamento de leituras OCR comuns → rank canônico
RANK_NORMALIZE = {
    "1": "A", "l": "A", "i": "A",   # OCR noise para Ás
    "0": "Q", "o": "Q",              # OCR noise para Q
    "10": "T",                        # 10 → T
}
VALID_RANKS = set("A23456789TJQK")

# Ranges HSV para detecção de naipe
# Red (hearts ♥ / diamonds ♦)
RED_LOWER1 = np.array([0,   100, 80])
RED_UPPER1 = np.array([10,  255, 255])
RED_LOWER2 = np.array([160, 100, 80])
RED_UPPER2 = np.array([180, 255, 255])

# Dark (spades ♠ / clubs ♣) — pixels muito escuros
DARK_THRESHOLD = 60   # V < 60 in HSV = very dark


class CardOCR:
    """
    Extrator de cartas sem templates.
    Usa OCR no canto da carta para rank + análise de cor para naipe.
    """

    def extract_cards(
        self,
        region_img: np.ndarray,
        n_cards: int,
        orientation: str = "horizontal",
    ) -> list[str]:
        """
        Divide a região em n_cards slots e extrai cada carta.

        Args:
            region_img: Imagem da região (hero_cards ou board)
            n_cards: Número de cartas esperadas (2 para hero, 3-5 para board)
            orientation: 'horizontal' (lado a lado) ou 'vertical'

        Returns:
            Lista de cartas: ["Ah", "Kd", "2c"] ou [] se não detectar
        """
        if not CV2_AVAILABLE or not OCR_AVAILABLE:
            return []
        if region_img is None or region_img.size == 0:
            return []

        slots = self._split_into_slots(region_img, n_cards, orientation)
        cards = []
        for slot in slots:
            card = self._extract_single_card(slot)
            if card:
                cards.append(card)

        return cards

    def auto_detect_n_cards(self, region_img: np.ndarray, max_cards: int = 5) -> int:
        """
        Tenta detectar quantas cartas estão visíveis numa região
        analisando a quantidade de áreas claras (faces de carta).
        """
        if not CV2_AVAILABLE:
            return 0

        gray = cv2.cvtColor(region_img, cv2.COLOR_BGR2GRAY)
        _, binary = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY)

        # Verifica colunas verticais de pixels brancos (faces de carta)
        w = region_img.shape[1]
        card_w_estimate = w // max_cards
        count = 0
        for i in range(max_cards):
            col_start = i * card_w_estimate
            col_end = col_start + card_w_estimate
            col_slice = binary[:, col_start:col_end]
            white_ratio = np.sum(col_slice > 200) / col_slice.size
            if white_ratio > 0.30:   # 30% de pixels brancos → tem carta
                count += 1

        return max(count, 0)

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _split_into_slots(
        self,
        img: np.ndarray,
        n: int,
        orientation: str,
    ) -> list[np.ndarray]:
        """Divide a imagem em n fatias iguais."""
        slots = []
        if orientation == "horizontal":
            w = img.shape[1]
            slot_w = w // n
            for i in range(n):
                x1 = i * slot_w
                x2 = x1 + slot_w if i < n - 1 else w
                slots.append(img[:, x1:x2])
        else:
            h = img.shape[0]
            slot_h = h // n
            for i in range(n):
                y1 = i * slot_h
                y2 = y1 + slot_h if i < n - 1 else h
                slots.append(img[y1:y2, :])
        return slots

    def _extract_single_card(self, card_img: np.ndarray) -> Optional[str]:
        """Extrai rank + naipe de uma imagem de carta individual."""
        # Localiza a face branca da carta dentro do slot (remove felt ao redor)
        face = self._crop_card_face(card_img)
        rank = self._ocr_rank(face)
        if not rank:
            return None

        suit = self._detect_suit(face)
        if not suit:
            return None

        return rank + suit

    def _crop_card_face(self, card_img: np.ndarray) -> np.ndarray:
        """
        Detecta a região branca da carta (sem o felt verde ao redor) e retorna
        apenas a face. Se não encontrar, retorna a imagem original.
        """
        if not CV2_AVAILABLE:
            return card_img
        gray = cv2.cvtColor(card_img, cv2.COLOR_BGR2GRAY)
        _, white = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY)
        contours, _ = cv2.findContours(white, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return card_img
        largest = max(contours, key=cv2.contourArea)
        x, y, cw, ch = cv2.boundingRect(largest)
        # Rejeita regiões muito pequenas (ruído)
        if cw < 10 or ch < 10:
            return card_img
        return card_img[y:y+ch, x:x+cw]

    def _ocr_rank(self, card_face: np.ndarray) -> Optional[str]:
        """
        OCR no canto superior esquerdo da FACE da carta (sem felt) para o rank.
        Usa os top 35% x left 40% da face — onde o rank fica sem os símbolos centrais.
        """
        h, w = card_face.shape[:2]
        corner = card_face[:int(h * 0.35), :int(w * 0.40)]
        if corner.size == 0:
            return None

        gray = cv2.cvtColor(corner, cv2.COLOR_BGR2GRAY)
        # Upscale 8x + limiar fixo (fundo ~240, texto ~20)
        up = cv2.resize(gray, None, fx=8, fy=8, interpolation=cv2.INTER_CUBIC)
        _, thresh = cv2.threshold(up, 150, 255, cv2.THRESH_BINARY_INV)

        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
        thresh = cv2.dilate(thresh, kernel, iterations=1)

        whitelist = "tessedit_char_whitelist=A123456789TJQKtjqk"
        for psm in ["--psm 10", "--psm 8", "--psm 13"]:
            raw = pytesseract.image_to_string(thresh, config=f"{psm} -c {whitelist}").strip()
            rank = self._normalize_rank(raw)
            if rank:
                return rank

        return None

    def _normalize_rank(self, raw: str) -> Optional[str]:
        """Limpa e normaliza o texto OCR para um rank válido."""
        text = raw.upper().strip()

        # "10" e variantes comuns de OCR — checar ANTES do mapeamento char a char
        for ten in ["10", "1O", "IO", "I0", "LO", "L0"]:
            if ten in text:
                return "T"

        for char in text:
            if char in VALID_RANKS:
                return char
            mapped = RANK_NORMALIZE.get(char.lower())
            if mapped:
                return mapped

        return None

    def _detect_suit(self, card_img: np.ndarray) -> Optional[str]:
        """
        Detecta o naipe pela cor dominante.
        Prioriza o CANTO superior esquerdo da carta (símbolo pequeno junto ao rank),
        que fica acima do label de nome do jogador que pode cobrir o centro.
        Fallback: centro da carta para layouts sem label sobreposto.
        """
        h, w = card_img.shape[:2]

        # Prioridade 1: canto superior esquerdo (top 55%, left 50%)
        # O naipe aparece como símbolo abaixo do rank nessa área
        corner = card_img[:int(h * 0.55), :int(w * 0.50)]
        suit = self._suit_from_region(corner)
        if suit:
            return suit

        # Fallback: centro da carta (pode estar coberto por label de nome)
        center = card_img[int(h*0.3):int(h*0.7), int(w*0.15):int(w*0.85)]
        return self._suit_from_region(center)

    def _suit_from_region(self, region: np.ndarray) -> Optional[str]:
        """
        Detecta família do naipe (vermelho vs escuro) e distingue dentro da família.
        Exclui pixels verdes (felt da mesa) do cálculo de ratio para evitar falsos negativos.
        """
        if region.size == 0:
            return None

        hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)

        green_mask = cv2.inRange(hsv, np.array([35, 40, 30]), np.array([90, 255, 220]))
        red_mask = (
            cv2.inRange(hsv, RED_LOWER1, RED_UPPER1) |
            cv2.inRange(hsv, RED_LOWER2, RED_UPPER2)
        )
        dark_mask = cv2.inRange(hsv, np.array([0, 0, 0]), np.array([180, 255, DARK_THRESHOLD]))

        # Conta apenas pixels não-verdes como denominador
        non_green = max(1, int(np.sum(green_mask == 0)))
        red_ratio  = np.sum(red_mask > 0) / non_green
        dark_ratio = np.sum(dark_mask > 0) / non_green

        if red_ratio < 0.02 and dark_ratio < 0.02:
            return None

        if red_ratio > dark_ratio:
            return self._distinguish_red(region, hsv, red_mask)
        else:
            return self._distinguish_dark(region, hsv, dark_mask)

    def _distinguish_red(
        self,
        center: np.ndarray,
        hsv: np.ndarray,
        red_mask: np.ndarray,
    ) -> str:
        """
        Distingue ♥ de ♦ pela forma do contorno vermelho.
        ♦ (diamante) é mais alto que largo (aspect ratio > 1).
        ♥ (coração) é mais largo que alto (aspect ratio ≤ 1).
        """
        contours, _ = cv2.findContours(red_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if contours:
            largest = max(contours, key=cv2.contourArea)
            _, _, cw, ch = cv2.boundingRect(largest)
            if cw > 0:
                ar = ch / cw
                return "d" if ar > 1.1 else "h"
        return "h"  # default red

    def _distinguish_dark(
        self,
        center: np.ndarray,
        hsv: np.ndarray,
        dark_mask: np.ndarray,
    ) -> str:
        """
        Distingue ♠ de ♣ pela forma do contorno escuro.
        ♠ (espada) tem pico superior → centroide mais alto.
        ♣ (trevo) tende a ser mais simétrico/redondo.
        """
        contours, _ = cv2.findContours(dark_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if contours:
            largest = max(contours, key=cv2.contourArea)
            M = cv2.moments(largest)
            if M["m00"] > 0:
                cy = M["m01"] / M["m00"]
                h = center.shape[0]
                # Se centroide está na metade superior → ♠ (pico aponta pra cima)
                return "s" if cy < h * 0.45 else "c"
        return "s"  # default dark


class TemplateCaptureHelper:
    """
    Utilitário para capturar templates de cartas manualmente.
    Usado quando a carta específica é conhecida e quer salvar para template matching.
    """

    def __init__(self, templates_dir: Optional[str] = None) -> None:
        from pathlib import Path
        self.templates_dir = Path(templates_dir or
            Path(__file__).parent.parent.parent / "assets" / "card_templates")
        self.templates_dir.mkdir(parents=True, exist_ok=True)

    def save_card_template(self, img: np.ndarray, card_name: str) -> str:
        """
        Salva um template de carta.
        card_name: ex 'Ah', 'Kd', '2c'
        """
        path = self.templates_dir / f"{card_name}.png"
        cv2.imwrite(str(path), img)
        return str(path)

    def capture_from_screen(self, capturer, card_name: str) -> None:
        """
        Captura o hero_cards atual e salva como template da carta informada.
        Útil para construir o banco de templates carta a carta durante o jogo.
        """
        captures = capturer.capture_all()
        card_img = captures.get("hero_cards")
        if card_img is not None:
            path = self.save_card_template(card_img, card_name)
            print(f"[TEMPLATE] Salvo: {path}")
