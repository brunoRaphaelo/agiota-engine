# SKILLS.md — Como o AgiotaEngine "Pensa"

## 1. Matemática Fundamental

### Regra do 2 e 4 (Quick Equity Estimate)
```
Outs × 4 = equity aproximada no Flop (dois turnos restantes)
Outs × 2 = equity aproximada no Turn (um turno restante)
```
**Exemplo:** Flush draw = 9 outs → Flop: 9×4 = 36% equity

### Pot Odds
```
Pot Odds = Call / (Pot + Call)
```
**Exemplo:** Pote $100, call $25 → 25/(100+25) = 20% pot odds
**Decisão:** Se equity > pot odds → CALL/RAISE lucrativo

### Expected Value (EV)
```
EV = (P_win × Ganho) - (P_lose × Perda)
```
**Exemplo:** 40% equidade, ganho $200, perda $50
EV = (0.40 × 200) - (0.60 × 50) = 80 - 30 = **+$50** → CALL

### Implied Odds
Considera ganhos futuros se completar a mão.
Relevante contra Calling Stations (maior chance de pagar).

---

## 2. Teoria de Ranges

### Pre-Flop Ranges por Posição
```
UTG (Under The Gun):    Top 10% → AA-TT, AKs-AJs, AKo-AQo
MP (Middle Position):   Top 15% → TT-77, AJo+, KQs
CO (Cut-Off):           Top 25% → 66+, Ax suited, broadways
BTN (Button):           Top 40% → 44+, Ax, Kx suited, conectores
BB/SB:                  Defenders conforme pot odds
```

### Balanceamento de Range
- **Value hands:** Apostas por valor com top pair+
- **Bluff hands:** Apostas com equity (draws) ou blockers
- **Ratio ideal:** ~2:1 value:bluff no River

---

## 3. Perfis Psicanalíticos — Os 4 Quadrantes

```
              TIGHT (VPIP < 20%)
                     │
         Rock        │    TAG
      (Conservador)  │  (Tubarão)
                     │
PASSIVE ─────────────┼───────────── AGGRESSIVE
(AF < 2)             │              (AF > 3)
                     │
   Calling Station   │    LAG
     (Curioso)       │  (Maníaco)
                     │
              LOOSE (VPIP > 35%)
```

### TAG — Tight-Aggressive "O Tubarão"
- **VPIP:** 15-25% | **PFR:** 12-20% | **AF:** 3-5
- **Perfil:** Disciplinado, paciente, ataca quando tem vantagem
- **Fraqueza:** Previsível em bluffs (ranges apertados = credibilidade)
- **Estratégia contra:** Não fold equity em bluffs. Pagar com draws fortes. Fold marginals.
- **Psicanálise:** Ego estruturado, controle de impulsos elevado. Age por lógica.

### LAG — Loose-Aggressive "O Maníaco"
- **VPIP:** 35%+ | **PFR:** 25%+ | **AF:** 5+
- **Perfil:** Agressivo, imprevisível, pressiona constantemente
- **Fraqueza:** Over-bluffs. Weakens when faced with resistance.
- **Estratégia contra:** Trap com mãos fortes. Não bluffar. Deixar-se chamar.
- **Psicanálise:** Narcisismo e busca de dominância. Teste de limites constante.

### Rock — Tight-Passive "O Conservador"
- **VPIP:** < 15% | **PFR:** < 8% | **AF:** < 1.5
- **Perfil:** Joga apenas nuts, raramente aposta, folda pressão
- **Fraqueza:** Extremamente exploitável. Never bluffs. Fold equity máxima.
- **Estratégia contra:** Bluffar frequentemente. Nunca pagar value bets deles.
- **Psicanálise:** Aversão ao risco patológica. Medo de perder supera desejo de ganhar.

### Calling Station — Loose-Passive "O Curioso"
- **VPIP:** 40%+ | **PFR:** < 8% | **AF:** < 1.5
- **Perfil:** Chama tudo, raramente aposta, não folda
- **Fraqueza:** Paga demais. Sem fold equity contra eles.
- **Estratégia contra:** Value bet enorme. NUNCA bluffar. Apostas de valor em 3 ruas.
- **Psicanálise:** Curiosidade compulsiva. FOMO (Fear Of Missing Out) patológico.

---

## 4. Situações Especiais

### 3-Bet Pots
- Pot inflado pré-flop → SPR (Stack-to-Pot Ratio) baixo
- Com SPR < 3: Commit com Top Pair bom+
- Com SPR > 8: Precisa de equity forte para continuar

### Board Texture Analysis
```
Dry board (K72 rainbow):    Ranges apertados se beneficiam mais
Wet board (JT9 two-tone):   Draws e conectores ganham equidade
Paired board (KK2):         Trips/Boats dominam. Cuidado com slowplay.
```

### Position Advantage
- **IP (In Position):** +EV por informação adicional e controle do tamanho do pote
- **OOP (Out of Position):** Requer ranges mais fortes. Evitar multiway pots.

---

## 5. Decision Tree Simplificada

```
[ AÇÃO DO ENGINE ]
         │
    Tem equity?
    ┌────┴────┐
   SIM       NÃO
    │         │
Pot Odds    Fold equity?
favoráveis? ┌──┴──┐
┌──┴──┐    SIM   NÃO
SIM  NÃO    │     │
 │    │    BLUFF FOLD
VALUE FOLD  (se range balance ok)
BET/RAISE
```
