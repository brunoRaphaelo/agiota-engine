"""
Módulo de captura de tela passiva.
Suporta Wayland (via gnome-screenshot) e X11 (via PIL/mss).

Uso:
    capturer = ScreenCapturer(region=(x, y, width, height))
    frame = capturer.capture()
    capturer.save_debug(frame)
"""
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

try:
    import mss
    MSS_AVAILABLE = True
except ImportError:
    MSS_AVAILABLE = False

DEBUG_DIR = Path(__file__).parent.parent.parent / "data" / "captures"

# Backend detectado automaticamente
GNOME_SCREENSHOT = shutil.which("gnome-screenshot")
SCROT = shutil.which("scrot")


@dataclass
class Region:
    """Define uma região retangular na tela."""
    x: int
    y: int
    width: int
    height: int

    @property
    def bbox(self) -> tuple[int, int, int, int]:
        """Formato (left, top, right, bottom) para PIL/crop."""
        return (self.x, self.y, self.x + self.width, self.y + self.height)

    @property
    def pyautogui_region(self) -> tuple[int, int, int, int]:
        """Formato (x, y, width, height) para PyAutoGUI."""
        return (self.x, self.y, self.width, self.height)


@dataclass
class PokerRegions:
    """
    Mapeamento das regiões da mesa de poker na tela.
    Valores padrão para tela 1920×1080 com mesa em tela cheia.
    Calibre com: python3 -m src.vision.capture
    """
    table: Region = field(default_factory=lambda: Region(0, 0, 3440, 2520))
    hero_cards: Region = field(default_factory=lambda: Region(800, 540, 212, 78))
    board: Region = field(default_factory=lambda: Region(1495, 520, 506, 142))
    pot: Region = field(default_factory=lambda: Region(1713, 257, 67, 50))
    hero_stack: Region = field(default_factory=lambda: Region(803, 644, 50, 44))
    action_buttons: Region = field(default_factory=lambda: Region(2534, 1100, 898, 340))


class ScreenCapturer:
    """
    Captura passiva de tela para o AgiotaEngine.
    Detecta automaticamente o backend disponível:
      1. gnome-screenshot (Wayland/GNOME — recomendado)
      2. scrot (X11)
      3. mss (X11 fallback)
    """

    def __init__(self, regions: Optional[PokerRegions] = None) -> None:
        self.regions = regions or PokerRegions()
        DEBUG_DIR.mkdir(parents=True, exist_ok=True)
        self.backend = self._detect_backend()
        print(f"[Capture] Backend: {self.backend}")

    def _detect_backend(self) -> str:
        if GNOME_SCREENSHOT:
            return "gnome-screenshot"
        if SCROT:
            return "scrot"
        if MSS_AVAILABLE:
            return "mss"
        raise RuntimeError(
            "Nenhum backend de captura disponível.\n"
            "Instale: sudo apt install gnome-screenshot"
        )

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def capture_region(self, region: Region) -> np.ndarray:
        """Captura uma região específica e retorna array numpy BGR."""
        full = self._grab_full()
        return self._crop(full, region)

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
        """Captura tela inteira uma vez e recorta todas as regiões."""
        full = self._grab_full()
        return {
            "hero_cards":     self._crop(full, self.regions.hero_cards),
            "board":          self._crop(full, self.regions.board),
            "pot":            self._crop(full, self.regions.pot),
            "action_buttons": self._crop(full, self.regions.action_buttons),
            "hero_stack":     self._crop(full, self.regions.hero_stack),
        }

    def save_debug(self, frame: np.ndarray, label: str = "capture") -> Path:
        """Salva frame para debug com timestamp."""
        if not CV2_AVAILABLE:
            return Path()
        timestamp = int(time.time() * 1000)
        path = DEBUG_DIR / f"{label}_{timestamp}.png"
        cv2.imwrite(str(path), frame)
        return path

    def annotate_regions(self, frame: np.ndarray) -> np.ndarray:
        """Desenha retângulos coloridos sobre todas as regiões mapeadas."""
        if not CV2_AVAILABLE:
            return frame

        out = frame.copy()
        ox, oy = self.regions.table.x, self.regions.table.y

        def draw(r: Region, color: tuple, label: str) -> None:
            x, y = r.x - ox, r.y - oy
            cv2.rectangle(out, (x, y), (x + r.width, y + r.height), color, 2)
            cv2.putText(out, label, (x + 4, y + 16),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)

        draw(self.regions.hero_cards,     (0, 255, 0),   "HERO CARDS")
        draw(self.regions.board,          (255, 165, 0), "BOARD")
        draw(self.regions.pot,            (0, 255, 255), "POT")
        draw(self.regions.action_buttons, (255, 0, 255), "ACTIONS")
        draw(self.regions.hero_stack,     (255, 255, 0), "STACK")
        return out

    # ------------------------------------------------------------------
    # Internals — backends de captura
    # ------------------------------------------------------------------

    def _grab_full(self) -> np.ndarray:
        """Captura tela inteira via backend disponível."""
        if self.backend == "gnome-screenshot":
            return self._grab_gnome()
        if self.backend == "scrot":
            return self._grab_scrot()
        return self._grab_mss()

    def _grab_gnome(self) -> np.ndarray:
        """Captura via gnome-screenshot (funciona em Wayland/GNOME)."""
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            tmp = f.name

        result = subprocess.run(
            ["gnome-screenshot", "-f", tmp],
            capture_output=True,
            timeout=5,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"gnome-screenshot falhou: {result.stderr.decode()}"
            )

        img = Image.open(tmp)
        Path(tmp).unlink(missing_ok=True)
        return self._pil_to_bgr(img)

    def _grab_scrot(self) -> np.ndarray:
        """Captura via scrot (X11)."""
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            tmp = f.name

        subprocess.run(["scrot", tmp], check=True, timeout=5)
        img = Image.open(tmp)
        Path(tmp).unlink(missing_ok=True)
        return self._pil_to_bgr(img)

    def _grab_mss(self) -> np.ndarray:
        """Captura via mss (X11 fallback)."""
        import mss as _mss
        import mss.tools
        with _mss.mss() as sct:
            monitor = sct.monitors[1]  # monitor principal
            shot = sct.grab(monitor)
            img = Image.frombytes("RGB", shot.size, shot.rgb)
            return self._pil_to_bgr(img)

    @staticmethod
    def _pil_to_bgr(img: "Image.Image") -> np.ndarray:
        arr = np.array(img.convert("RGB"))
        if CV2_AVAILABLE:
            return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
        return arr

    @staticmethod
    def _crop(frame: np.ndarray, region: Region) -> np.ndarray:
        x, y, x2, y2 = region.bbox
        h, w = frame.shape[:2]
        x, y = max(0, x), max(0, y)
        x2, y2 = min(w, x2), min(h, y2)
        return frame[y:y2, x:x2]


def calibrate_interactive() -> PokerRegions:
    """
    Calibração via Tkinter — funciona nativamente no Wayland/GNOME.
    Captura a tela, exibe em janela Tk e deixa o usuário arrastar para selecionar
    cada região. Ao fechar a janela, imprime as coordenadas.
    """
    import tkinter as tk
    from tkinter import ttk

    print("[CALIBRATE] Capturando tela inteira via gnome-screenshot...")
    capturer = ScreenCapturer()
    full_bgr = capturer._grab_full()
    full_h, full_w = full_bgr.shape[:2]
    print(f"[CALIBRATE] Tela capturada: {full_w}x{full_h}px")

    # Converte BGR → RGB → PhotoImage
    full_rgb = full_bgr[:, :, ::-1]
    pil_img = Image.fromarray(full_rgb)

    # Escala para caber na tela
    DISPLAY_MAX_W, DISPLAY_MAX_H = 1600, 900
    scale = min(1.0, DISPLAY_MAX_W / full_w, DISPLAY_MAX_H / full_h)
    disp_w = int(full_w * scale)
    disp_h = int(full_h * scale)
    pil_disp = pil_img.resize((disp_w, disp_h), Image.LANCZOS)
    print(f"[CALIBRATE] Exibindo em: {disp_w}x{disp_h} (escala {scale:.2f})")

    REGIOES = [
        ("hero_cards",     "1/5 — Hero Cards (suas 2 cartas)"),
        ("board",          "2/5 — Board (cartas comunitárias)"),
        ("pot",            "3/5 — Pot (valor do pote)"),
        ("hero_stack",     "4/5 — Hero Stack (seu stack)"),
        ("action_buttons", "5/5 — Action Buttons (fold/check/call/raise)"),
    ]

    resultados: dict[str, Region] = {}
    cores = {"hero_cards": "lime", "board": "orange", "pot": "cyan",
              "hero_stack": "yellow", "action_buttons": "magenta"}

    root = tk.Tk()
    root.title("AgiotaEngine — Calibração")
    root.resizable(False, False)

    try:
        from PIL import ImageTk
        tk_img = ImageTk.PhotoImage(pil_disp)
    except ImportError:
        print("[ERRO] Instale: pip install Pillow")
        root.destroy()
        return PokerRegions()

    # --- Canvas com a screenshot ---
    canvas = tk.Canvas(root, width=disp_w, height=disp_h, cursor="crosshair")
    canvas.pack()
    canvas.create_image(0, 0, anchor=tk.NW, image=tk_img)

    # --- Label de instrução ---
    info_var = tk.StringVar(value=f"Arraste para selecionar: {REGIOES[0][1]}")
    lbl = tk.Label(root, textvariable=info_var, bg="#1e1e1e", fg="white",
                   font=("Courier", 12, "bold"), pady=6)
    lbl.pack(fill=tk.X)

    # Estado do drag
    estado = {"idx": 0, "rect": None, "x0": 0, "y0": 0}

    def on_press(e):
        estado["x0"], estado["y0"] = e.x, e.y
        if estado["rect"]:
            canvas.delete(estado["rect"])

    def on_drag(e):
        if estado["rect"]:
            canvas.delete(estado["rect"])
        nome = REGIOES[estado["idx"]][0]
        estado["rect"] = canvas.create_rectangle(
            estado["x0"], estado["y0"], e.x, e.y,
            outline=cores.get(nome, "red"), width=2
        )

    def on_release(e):
        idx = estado["idx"]
        nome, label = REGIOES[idx]
        x1, y1 = min(estado["x0"], e.x), min(estado["y0"], e.y)
        x2, y2 = max(estado["x0"], e.x), max(estado["y0"], e.y)

        # Converte para coordenadas originais
        rx = int(x1 / scale)
        ry = int(y1 / scale)
        rw = int((x2 - x1) / scale)
        rh = int((y2 - y1) / scale)
        resultados[nome] = Region(rx, ry, rw, rh)
        print(f"  [{idx+1}/5] {nome}: x={rx}, y={ry}, w={rw}, h={rh}")

        # Avança para próxima região
        next_idx = idx + 1
        estado["idx"] = next_idx

        if next_idx < len(REGIOES):
            info_var.set(f"Arraste para selecionar: {REGIOES[next_idx][1]}")
        else:
            info_var.set("Todas as regiões selecionadas! Feche a janela.")
            canvas.unbind("<ButtonPress-1>")
            canvas.unbind("<B1-Motion>")
            canvas.unbind("<ButtonRelease-1>")

    canvas.bind("<ButtonPress-1>",   on_press)
    canvas.bind("<B1-Motion>",       on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)

    root.mainloop()

    # Preenche regiões não selecionadas com defaults
    defaults = PokerRegions()
    regions = PokerRegions(
        hero_cards=resultados.get("hero_cards", defaults.hero_cards),
        board=resultados.get("board", defaults.board),
        pot=resultados.get("pot", defaults.pot),
        hero_stack=resultados.get("hero_stack", defaults.hero_stack),
        action_buttons=resultados.get("action_buttons", defaults.action_buttons),
    )

    print("\n[CALIBRATE] Cole isso em PokerRegions no capture.py:")
    for nome in ["hero_cards", "board", "pot", "hero_stack", "action_buttons"]:
        r = getattr(regions, nome)
        print(f"  {nome:<16} = Region({r.x}, {r.y}, {r.width}, {r.height})")

    return regions


if __name__ == "__main__":
    print("=== AgiotaEngine — Teste de Captura ===")
    capturer = ScreenCapturer()
    print("Capturando tela...")
    frame = capturer.capture_table()
    print(f"Frame: {frame.shape[1]}x{frame.shape[0]}px")
    annotated = capturer.annotate_regions(frame)
    path = capturer.save_debug(annotated, "calibration_preview")
    print(f"[OK] Preview salvo em: {path}")

    if CV2_AVAILABLE:
        print("[INFO] Abrindo preview — feche a janela para continuar.")
        cv2.imshow("AgiotaEngine — Regiões", annotated)
        cv2.waitKey(0)
        cv2.destroyAllWindows()
