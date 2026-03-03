# AgiotaEngine 🃏

Motor de decisão em tempo real para Poker Texas Hold'em.
Combina **Matemática de Equidade** + **Análise Psicanalítica de Oponentes** para sugerir ações com EV positivo.

---

## Arquitetura

```
┌─────────────────────────────────────────────────────┐
│                   AgiotaEngine                       │
│                                                      │
│  ┌──────────┐   ┌──────────┐   ┌──────────────────┐ │
│  │  VISION  │──▶│  ENGINE  │──▶│      HUD         │ │
│  │  MODULE  │   │  MODULE  │   │  (Terminal/      │ │
│  │          │   │          │   │   Overlay)       │ │
│  │ OpenCV   │   │ Math EV  │   │                  │ │
│  │ OCR      │   │ Psych    │   │ Ação Sugerida    │ │
│  │ PyAutoGUI│   │ Profiles │   │ Perfil Oponente  │ │
│  └──────────┘   └────┬─────┘   └──────────────────┘ │
│                      │                               │
│                 ┌────▼─────┐                         │
│                 │ DATABASE │                         │
│                 │ SQLite   │                         │
│                 │ VPIP/PFR │                         │
│                 │ AF/Stats │                         │
│                 └──────────┘                         │
└─────────────────────────────────────────────────────┘
```

## Módulos

### `/src/vision/` — Captura e OCR
- `capture.py` — Captura de tela via PyAutoGUI
- `extractor.py` — Extração de estado do jogo (cartas, pote, stacks)
- `card_detector.py` — Reconhecimento de cartas via OpenCV template matching

### `/src/engine/` — Motor de Decisão
- `equity.py` — Cálculo de equidade (Regra do 2 e 4, Monte Carlo)
- `pot_odds.py` — Cálculo de Pot Odds e Required Equity
- `profiler.py` — Classificação psicanalítica de oponentes
- `decision.py` — Combinador EV+ (math + psych)

### `/src/database/` — Persistência
- `models.py` — Schema SQLite
- `repository.py` — CRUD de jogadores e histórico
- `stats.py` — Cálculo de VPIP, PFR, AF

## Fluxo de Dados

```
Tela do Poker Client
      │
      ▼
[capture.py] → Screenshot da região definida
      │
      ▼
[extractor.py] → GameState {hand, board, pot, stacks, actions}
      │
      ▼
[decision.py] ←── [database] ← histórico de oponentes
      │
      ▼
[HUD] → "RAISE 3x | EV: +$4.20 | Villain: LAG (Maníaco)"
```

## Métricas de Oponentes

| Métrica | Descrição | Fórmula |
|---------|-----------|---------|
| VPIP | Voluntary Put In Pot | hands_entered / hands_dealt |
| PFR | Pre-Flop Raise | pf_raises / hands_dealt |
| AF | Aggression Factor | (bets + raises) / calls |
| WTSD | Went To Showdown | showdowns / hands_seen_flop |

## Instalação

```bash
# Clonar e configurar ambiente
git clone <repo>
cd agiota_engine
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Instalar Tesseract OCR
sudo apt install tesseract-ocr tesseract-ocr-eng

# Inicializar banco de dados
python -m src.database.models

# Executar
python main.py
```

## Segurança

O sistema opera de forma **completamente passiva** — apenas leitura de tela via screenshot.
Nenhuma interação com o cliente de poker é realizada.

---

*"Não jogue com emoção. Jogue com EV."*
