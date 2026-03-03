"""
Módulo de captura de tela passiva.
Captura regiões específicas do cliente de poker via PyAutoGUI ou PIL.

Uso:
    capturer = ScreenCapturer(region=(x, y, width, height))
    frame = capturer.capture()
    capturer.save_debug(frame)
"""
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np

try:
    import pyautogui
    PYAUTOGUI_AVAILABLE = True
except Exception:
    PYAUTOGUI_AVAILABLE = False

try:
    from PIL import Image, ImageGrab
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

DEBUG_DIR = Path(__file__).parent.parent.parent / "data" / "captures"


@dataclass
class Region:
    """Define uma região retangular na tela."""
    x: int
    y: int
    width: int
    height: int

    @property
    def bbox(self) -> tuple[int, int, int, int]:
        """Formato (left, top, right, bottom) para PIL."""
        return (self.x, self.y, self.x + self.width, self.y + self.height)

    @property
    def pyautogui_region(self) -> tuple[int, int, int, int]:
        """Formato (x, y, width, height) para PyAutoGUI."""
        return (self.x, self.y, self.width, self.height)


@dataclass
class PokerRegions:
    """
    Mapeamento das regiões da mesa de poker na tela.
    Calibre conforme o cliente e resolução usados.
    """
    # Região completa da mesa (para debug)
    table: Region = field(default_factory=lambda: Region(0, 0, 1280, 720))

    # Cartas da mão do hero (2 cartas)
    hero_cards: Region = field(default_factory=lambda: Region(560, 580, 160, 80))

    # Cartas comunitárias (board)
    board: Region = field(default_factory=lambda: Region(390, 310, 500, 90))

    # Pote total
    pot: Region = field(default_factory=lambda: Region(540, 270, 200, 30))

    # Stacks dos jogadores (ajustar por seat)
    hero_stack: Region = field(default_factory=lambda: Region(560, 650, 160, 25))

    # Área de ações disponíveis (botões)
    action_buttons: Region = field(default_factory=lambda: Region(820, 630, 440, 70))


class ScreenCapturer:
    """
    Captura passiva de tela para o AgiotaEngine.
    Suporta captura via PIL (ImageGrab) ou PyAutoGUI como fallback.
    """

    def __init__(self, regions: Optional[PokerRegions] = None) -> None:
        self.regions = regions or PokerRegions()
        DEBUG_DIR.mkdir(parents=True, exist_ok=True)

        if not PIL_AVAILABLE and not PYAUTOGUI_AVAILABLE:
            raise RuntimeError(
                "Nenhuma biblioteca de captura disponível. "
                "Instale: pip install Pillow pyautogui"
            )

    def capture_region(self, region: Region) -> np.ndarray:
        """Captura uma região específica e retorna como array numpy (BGR)."""
        img = self._grab(region)
        return self._to_cv2(img)

    def capture_table(self) -> np.ndarray:
        return self.capture_region(self.regions.table)

    def capture_hero_cards(self) -> np.ndarray:
        return self.capture_region(self.regions.hero_cards)

    def capture_board(self) -> np.ndarray:
        return self.capture_region(self.regions.board)

    def capture_pot(self) -> np.ndarray:
        return self.capture_region(self.regions.pot)

    def capture_action_buttons(self) -> np.ndarray:
        return self.capture_region(self.regions.action_buttons)

    def capture_all(self) -> dict[str, np.ndarray]:
        """Captura todas as regiões de uma vez (minimiza diferença de timestamp)."""
        return {
            "hero_cards":     self.capture_hero_cards(),
            "board":          self.capture_board(),
            "pot":            self.capture_pot(),
            "action_buttons": self.capture_action_buttons(),
            "hero_stack":     self.capture_region(self.regions.hero_stack),
        }

    def save_debug(self, frame: np.ndarray, label: str = "capture") -> Path:
        """Salva frame para debug com timestamp."""
        if not CV2_AVAILABLE:
            return Path()
        timestamp = int(time.time() * 1000)
        path = DEBUG_DIR / f"{label}_{timestamp}.png"
        import cv2
        cv2.imwrite(str(path), frame)
        return path

    def annotate_regions(self, frame: np.ndarray) -> np.ndarray:
        """Desenha retângulos coloridos mostrando todas as regiões mapeadas."""
        if not CV2_AVAILABLE:
            return frame

        import cv2
        out = frame.copy()
        table_origin = (self.regions.table.x, self.regions.table.y)

        def draw(region: Region, color: tuple, label: str) -> None:
            x = region.x - table_origin[0]
            y = region.y - table_origin[1]
            cv2.rectangle(out, (x, y), (x + region.width, y + region.height), color, 2)
            cv2.putText(out, label, (x + 4, y + 16),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1)

        draw(self.regions.hero_cards,     (0, 255, 0),   "HERO CARDS")
        draw(self.regions.board,          (255, 165, 0), "BOARD")
        draw(self.regions.pot,            (0, 255, 255), "POT")
        draw(self.regions.action_buttons, (255, 0, 255), "ACTIONS")
        draw(self.regions.hero_stack,     (255, 255, 0), "STACK")
        return out

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _grab(self, region: Region) -> "Image.Image":
        if PIL_AVAILABLE:
            return ImageGrab.grab(bbox=region.bbox)
        # Fallback: PyAutoGUI
        screenshot = pyautogui.screenshot(region=region.pyautogui_region)
        return screenshot

    @staticmethod
    def _to_cv2(img: "Image.Image") -> np.ndarray:
        """Converte PIL Image → numpy array BGR (OpenCV format)."""
        arr = np.array(img.convert("RGB"))
        if CV2_AVAILABLE:
            import cv2
            return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
        return arr


def calibrate_interactive() -> PokerRegions:
    """
    Utilitário de calibração: exibe a tela inteira e deixa o usuário
    selecionar as regiões via cv2.selectROI.
    """
    if not CV2_AVAILABLE:
        print("[CALIBRATE] OpenCV não disponível. Instale: pip install opencv-python")
        return PokerRegions()

    import cv2
    print("[CALIBRATE] Capturando tela inteira...")
    if PIL_AVAILABLE:
        full = np.array(ImageGrab.grab())
    else:
        full = np.array(pyautogui.screenshot())

    full_bgr = cv2.cvtColor(full, cv2.COLOR_RGB2BGR)

    def select(label: str) -> Region:
        print(f"\n[CALIBRATE] Selecione a região: {label}")
        print("  → Arraste para selecionar | ENTER para confirmar | C para cancelar")
        roi = cv2.selectROI(label, full_bgr, fromCenter=False, showCrosshair=True)
        cv2.destroyWindow(label)
        x, y, w, h = roi
        print(f"  → Região: x={x}, y={y}, w={w}, h={h}")
        return Region(x, y, w, h)

    regions = PokerRegions(
        hero_cards=select("Hero Cards (suas 2 cartas)"),
        board=select("Board (cartas comunitárias)"),
        pot=select("Pot (valor do pote)"),
        hero_stack=select("Hero Stack (seu stack)"),
        action_buttons=select("Action Buttons (check/bet/raise/fold)"),
    )

    print("\n[CALIBRATE] Regiões configuradas:")
    print(f"  hero_cards:     {regions.hero_cards}")
    print(f"  board:          {regions.board}")
    print(f"  pot:            {regions.pot}")
    print(f"  hero_stack:     {regions.hero_stack}")
    print(f"  action_buttons: {regions.action_buttons}")
    return regions


if __name__ == "__main__":
    import cv2
    print("=== AgiotaEngine — Teste de Captura ===")
    capturer = ScreenCapturer()
    frame = capturer.capture_table()
    annotated = capturer.annotate_regions(frame)
    path = capturer.save_debug(annotated, "calibration_preview")
    print(f"[OK] Preview salvo em: {path}")
    print("[INFO] Abrindo preview (feche para continuar)...")
    cv2.imshow("AgiotaEngine — Região Preview", annotated)
    cv2.waitKey(0)
    cv2.destroyAllWindows()
