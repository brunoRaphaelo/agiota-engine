"""
Testa a extração de dados das regiões calibradas.
Rode com o cliente de poker aberto e em uma mão ativa.
"""
from src.vision.capture import ScreenCapturer
from src.vision.extractor import GameStateExtractor, OCRExtractor, ImagePreprocessor
import cv2
from pathlib import Path

DEBUG_DIR = Path("data/captures")
DEBUG_DIR.mkdir(parents=True, exist_ok=True)

capturer = ScreenCapturer()
ocr = OCRExtractor()

print("=== Capturando regiões ===")
captures = capturer.capture_all()

# Salva cada região como PNG para inspeção visual
for nome, img in captures.items():
    path = DEBUG_DIR / f"region_{nome}.png"
    cv2.imwrite(str(path), img)
    print(f"  [{nome}] {img.shape[1]}x{img.shape[0]}px → {path}")

print("\n=== OCR por região ===")

pot = ocr.extract_number(captures["pot"])
stack = ocr.extract_number(captures["hero_stack"])
actions = ocr.extract_actions(captures["action_buttons"])

# Texto bruto para debug
pot_raw = ocr.extract_text(captures["pot"])
stack_raw = ocr.extract_text(captures["hero_stack"])
board_raw = ocr.extract_text(captures["board"])
cards_raw = ocr.extract_text(captures["hero_cards"])

# Debug bruto das ações — mostra o que cada modo de threshold lê
import pytesseract
from src.vision.extractor import ImagePreprocessor
print("\n=== DEBUG ACTION BUTTONS (texto bruto) ===")
for invert in [False, True]:
    processed = ImagePreprocessor.prepare_for_ocr(captures["action_buttons"], invert=invert)
    for psm in ["--psm 6", "--psm 11", "--psm 3"]:
        raw = pytesseract.image_to_string(processed, config=psm).strip()
        if raw:
            print(f"  [invert={invert}][{psm}] → {repr(raw[:120])}")

print(f"\n=== OCR por região ===")
call_amount  = ocr.extract_call_amount(captures["action_buttons"])
raise_amount = ocr.extract_raise_amount(captures["action_buttons"])

print(f"  POT        → valor: {pot}  | raw: {repr(pot_raw)}")
print(f"  HERO STACK → valor: {stack} | raw: {repr(stack_raw)}")
print(f"  ACTIONS    → {actions}")
print(f"  CALL AMT   → {call_amount}")
print(f"  RAISE AMT  → {raise_amount}")
print(f"  BOARD raw  → {repr(board_raw)}")
print(f"  CARDS raw  → {repr(cards_raw)}")

print("\n=== GameState completo ===")
extractor = GameStateExtractor()
state = extractor.extract(captures)
print(f"  Street:  {state.street}")
print(f"  Hand:    {state.hero_cards}")
print(f"  Board:   {state.board}")
print(f"  Pot:     {state.pot}")
print(f"  Stack:   {state.hero_stack}")
print(f"  Call:    {state.call_amount}")
print(f"  Raise:   {state.raise_amount}")
print(f"  Actions: {state.available_actions}")
print(f"\nPNGs salvos em: {DEBUG_DIR.resolve()}")
