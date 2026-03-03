"""
Diagnóstico de pré-processamento OCR.
Gera variações de threshold para cada região e salva para inspeção visual.
"""
import cv2
import numpy as np
import pytesseract
from pathlib import Path
from src.vision.capture import ScreenCapturer
from src.vision.extractor import ImagePreprocessor

DEBUG_DIR = Path("data/captures/preprocess")
DEBUG_DIR.mkdir(parents=True, exist_ok=True)

CONFIGS = [
    ("--psm 7 -c tessedit_char_whitelist=0123456789.$,", "numeros"),
    ("--psm 7", "texto_livre"),
    ("--psm 6", "bloco"),
    ("--psm 13", "linha_raw"),
]

def test_region(nome: str, img: np.ndarray) -> None:
    print(f"\n{'='*50}")
    print(f"REGIÃO: {nome} ({img.shape[1]}x{img.shape[0]}px)")

    gray = ImagePreprocessor.to_gray(img)
    up   = ImagePreprocessor.upscale(gray, 3.0)

    variações = {
        "1_original":          img,
        "2_gray":              gray,
        "3_upscale_3x":        up,
        "4_thresh_normal":     ImagePreprocessor.threshold(up, invert=False),
        "5_thresh_invertido":  ImagePreprocessor.threshold(up, invert=True),
        "6_adaptive":          cv2.adaptiveThreshold(
                                   up, 255,
                                   cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                   cv2.THRESH_BINARY, 11, 2),
        "7_adaptive_inv":      cv2.adaptiveThreshold(
                                   up, 255,
                                   cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                   cv2.THRESH_BINARY_INV, 11, 2),
    }

    for var_nome, var_img in variações.items():
        path = DEBUG_DIR / f"{nome}_{var_nome}.png"
        cv2.imwrite(str(path), var_img)

    # OCR em cada variação
    for var_nome, var_img in list(variações.items())[2:]:  # pula original/gray
        if len(var_img.shape) == 3:
            var_gray = cv2.cvtColor(var_img, cv2.COLOR_BGR2GRAY)
        else:
            var_gray = var_img

        for cfg, cfg_nome in CONFIGS[:2]:
            texto = pytesseract.image_to_string(var_gray, config=cfg).strip()
            if texto:
                print(f"  [{var_nome}] [{cfg_nome}] → {repr(texto)}")

capturer = ScreenCapturer()
print("[*] Capturando tela...")
captures = capturer.capture_all()

for nome, img in captures.items():
    test_region(nome, img)

print(f"\n[OK] Imagens salvas em: {DEBUG_DIR.resolve()}")
print("     Abra a pasta para inspecionar visualmente cada variação.")
