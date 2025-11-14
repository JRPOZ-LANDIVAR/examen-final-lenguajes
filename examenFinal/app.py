from flask import Flask, request, render_template_string, send_file
import io
from reportlab.pdfgen import canvas

app = Flask(__name__)

# ==========================
# 1. Utilidades de gramáticas
# ==========================

def is_nonterminal(symbol: str) -> bool:
    """Un símbolo es no terminal si está en mayúscula."""
    return symbol.isupper()


def is_terminal(symbol: str) -> bool:
    """Un símbolo es terminal si NO es no-terminal y no es epsilon."""
    return not is_nonterminal(symbol) and symbol != "ε"


def parse_grammar(text: str):
    """
    Convierte el texto escrito por el usuario en una lista de producciones.
    Formato esperado:
        S -> aSb
        S -> ab
        A -> aA | b
    Soporta también:
        S → aSb
    """
    productions = []
    lines = text.splitlines()

    for line in lines:
        line = line.strip()

        # ignorar líneas vacías o comentarios
        if not line or line.startswith("#"):
            continue

        # detectar flecha
        if "->" in line:
            left, right = line.split("->", 1)
        elif "→" in line:
            left, right = line.split("→", 1)
        else:
            # línea no válida, la ignoramos
            continue

        left = left.strip()
        right = right.strip()

        if not left or not right:
            continue

        # varias alternativas con |
        alternatives = [alt.strip() for alt in right.split("|")]

        for alt in alternatives:
            if alt == "ε" or alt == "":
                rhs_symbols = ["ε"]
            else:
                # cada carácter es un símbolo (simplificación)
                rhs_symbols = list(alt)

            lhs_symbols = list(left)

            productions.append({
                "lhs": lhs_symbols,
                "rhs": rhs_symbols,
                "raw": f"{left} -> {alt if alt else 'ε'}"
            })

    if not productions:
        raise ValueError("No se encontraron producciones válidas en la gramática.")

    return productions


def classify_grammar(text: str):
    """
    Clasifica la gramática en Tipo 3, 2, 1 o 0 y genera una explicación
    detallada de cada producción.
    """
    productions = parse_grammar(text)

    explanation = []
    explanation.append("== INICIO DEL ANÁLISIS DE LA GRAMÁTICA ==")

    # Flags globales
    is_type3 = True   # Regular
    is_type2 = True   # Libre de contexto
    is_type1 = True   # Sensible al contexto

    saw_left_linear = False
    saw_right_linear = False

    start_symbol = productions[0]["lhs"][0]

    for prod in productions:
        lhs = prod["lhs"]
        rhs = prod["rhs"]
        raw = prod["raw"]

        lhs_len = len(lhs)
        rhs_len = 0 if rhs == ["ε"] else len(rhs)

        explanation.append("")
        explanation.append(f"Regla analizada: {raw}")
        explanation.append("  Análisis por tipo:")

        # ========= TIPO 2 (GLC) =========
        if lhs_len == 1 and is_nonterminal(lhs[0]):
            explanation.append("  - [Tipo 2] Cumple: LHS es una sola variable no terminal (forma A -> α).")
        else:
            is_type2 = False
            explanation.append("  - [Tipo 2] Rompe: LHS no es una sola variable no terminal, por lo que no respeta A -> α.")

        # ========= TIPO 3 (Regular) =========
        if not (lhs_len == 1 and is_nonterminal(lhs[0])):
            if is_type3:
                explanation.append("  - [Tipo 3] Rompe: LHS debe ser una sola variable no terminal.")
            is_type3 = False
        else:
            if rhs == ["ε"]:
                explanation.append("  - [Tipo 3] Caso especial: A -> ε. Se acepta de forma provisoria (depende de la convención).")
            else:
                if rhs_len == 1 and is_terminal(rhs[0]):
                    explanation.append("  - [Tipo 3] Cumple: producción de la forma A -> a (solo un terminal).")
                elif rhs_len == 2:
                    first_is_t = is_terminal(rhs[0])
                    second_is_nt = is_nonterminal(rhs[1])
                    first_is_nt = is_nonterminal(rhs[0])
                    second_is_t = is_terminal(rhs[1])

                    if first_is_t and second_is_nt:
                        saw_right_linear = True
                        explanation.append("  - [Tipo 3] Cumple: producción de la forma A -> aB (lineal por la derecha).")
                    elif first_is_nt and second_is_t:
                        saw_left_linear = True
                        explanation.append("  - [Tipo 3] Cumple: producción de la forma A -> Ba (lineal por la izquierda).")
                    else:
                        if is_type3:
                            explanation.append("  - [Tipo 3] Rompe: RHS no tiene forma A -> a, A -> aB o A -> Ba.")
                        is_type3 = False
                else:
                    if is_type3:
                        explanation.append("  - [Tipo 3] Rompe: RHS tiene longitud mayor a 2 o mezcla símbolos de forma no regular.")
                    is_type3 = False

        if saw_left_linear and saw_right_linear and is_type3:
            is_type3 = False
            explanation.append("  - [Tipo 3] Rompe: se mezclan producciones lineales a izquierda y derecha en la misma gramática.")

        # ========= TIPO 1 (Sensibles al contexto) =========
        if rhs == ["ε"]:
            if lhs_len == 1 and lhs[0] == start_symbol:
                explanation.append("  - [Tipo 1] Caso especial: S -> ε. Permitido solo si S no aparece en ningún RHS (se verificará al final).")
            else:
                if is_type1:
                    explanation.append("  - [Tipo 1] Rompe: solo se permite producción ε desde el símbolo inicial S.")
                is_type1 = False
        else:
            if rhs_len < lhs_len:
                if is_type1:
                    explanation.append("  - [Tipo 1] Rompe: |RHS| < |LHS| (producción acortadora, no permitida en Tipo 1).")
                is_type1 = False
            else:
                explanation.append("  - [Tipo 1] Cumple: |RHS| >= |LHS| (no acortadora).")

            if any(is_nonterminal(s) for s in lhs):
                explanation.append("  - [Tipo 1] Cumple: LHS contiene al menos una variable (no terminal).")
            else:
                if is_type1:
                    explanation.append("  - [Tipo 1] Rompe: LHS no contiene ninguna variable no terminal.")
                is_type1 = False

    # Verificación adicional: S -> ε y aparición de S en RHS
    has_start_epsilon = any(
        p["lhs"] == [start_symbol] and p["rhs"] == ["ε"] for p in productions
    )
    if has_start_epsilon:
        appears_in_rhs = any(start_symbol in p["rhs"] for p in productions)
        if appears_in_rhs:
            if is_type1:
                explanation.append("")
                explanation.append("Verificación global de Tipo 1:")
            is_type1 = False
            explanation.append(
                "  - [Tipo 1] Rompe: existe S -> ε pero S aparece en algún RHS; esto viola la condición especial de Tipo 1."
            )

    # ========= CONCLUSIÓN GLOBAL =========
    explanation.append("")
    explanation.append("== RESUMEN GLOBAL POR TIPO ==")

    if is_type3:
        explanation.append("  • Tipo 3 (Regular): Todas las producciones respetan las formas permitidas A -> a, A -> aB o A -> Ba (y casos especiales de ε).")
    else:
        explanation.append("  • Tipo 3 (Regular): Se encontró al menos una producción que no cumple las formas A -> a, A -> aB o A -> Ba; la gramática NO es regular.")

    if is_type2:
        explanation.append("  • Tipo 2 (Libre de Contexto): Todas las producciones tienen un único no terminal en el LHS (forma A -> α).")
    else:
        explanation.append("  • Tipo 2 (Libre de Contexto): Hay producciones cuyo LHS no es una sola variable no terminal; la gramática NO es GLC pura.")

    if is_type1:
        explanation.append("  • Tipo 1 (Sensibles al Contexto): No hay producciones acortadoras (|RHS| >= |LHS|) salvo el caso especial S -> ε correctamente manejado.")
    else:
        explanation.append("  • Tipo 1 (Sensibles al Contexto): Existen producciones acortadoras o usos inválidos de ε; la gramática NO es Tipo 1.")

    explanation.append("")
    explanation.append("== CLASIFICACIÓN FINAL ==")

    if is_type3:
        tipo = "Tipo 3 – Gramática Regular"
        explanation.append("Conclusión: La gramática cumple todas las restricciones de Tipo 3, por lo que es REGULAR (y también automáticamente Tipo 2, 1 y 0).")
    elif is_type2:
        tipo = "Tipo 2 – Gramática Libre de Contexto"
        explanation.append("Conclusión: La gramática no es Regular, pero sí cumple las restricciones de las GLC (Tipo 2).")
    elif is_type1:
        tipo = "Tipo 1 – Gramática Sensible al Contexto"
        explanation.append("Conclusión: La gramática no es Tipo 3 ni Tipo 2, pero sí cumple las restricciones de las gramáticas sensibles al contexto (Tipo 1).")
    else:
        tipo = "Tipo 0 – Gramática Recursivamente Enumerable"
        explanation.append("Conclusión: La gramática solo cumple las condiciones más generales; es una gramática Tipo 0 (recursivamente enumerable).")

    return tipo, explanation


# ===========================================
# 2. Navegación común
# ===========================================

BASE_NAV = """
<div class="nav-zone">
  <a href="/" style="text-decoration:none;">
    <button type="button">Modo clasificador</button>
  </a>
  <a href="/tutor" style="text-decoration:none;">
    <button type="button">Modo tutor</button>
  </a>
  <a href="/comparar" style="text-decoration:none;">
    <button type="button">Comparador</button>
  </a>
</div>
"""

# ===========================================
# 3. PLANTILLAS HTML
# ===========================================

# -------- 3.1 Página principal --------
PAGE_TEMPLATE_MAIN = """
<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <title>Chomsky Classifier AI</title>
  <style>
    * { box-sizing: border-box; }

    body {
      margin: 0;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: radial-gradient(circle at top, #1e293b 0, #020617 55%, #000 100%);
      color: #e5e7eb;
      min-height: 100vh;
      display: flex;
      justify-content: center;
      padding: 20px;
    }

    .page-container {
      width: 100%;
      max-width: 980px;
      background: rgba(15, 23, 42, 0.96);
      border-radius: 22px;
      border: 1px solid rgba(148, 163, 184, 0.35);
      box-shadow: 0 18px 60px rgba(15, 23, 42, 0.9);
      padding: 18px 20px 20px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }

    .top-bar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      border-bottom: 1px solid rgba(30, 64, 175, 0.6);
      padding-bottom: 10px;
    }

    .title-zone {
      display: flex;
      align-items: center;
      gap: 10px;
    }

    .logo-circle {
      width: 38px;
      height: 38px;
      border-radius: 999px;
      background: radial-gradient(circle at 30% 20%, #38bdf8, #0f172a);
      display: flex;
      align-items: center;
      justify-content: center;
      border: 1px solid rgba(148, 163, 184, 0.7);
      box-shadow: 0 0 15px rgba(56, 189, 248, 0.7);
    }

    .logo-dot {
      width: 14px;
      height: 14px;
      border-radius: 999px;
      background: radial-gradient(circle, #22c55e, #14532d);
      box-shadow: 0 0 12px rgba(34, 197, 94, 1);
    }

    .title-text-main {
      font-size: 18px;
      font-weight: 600;
    }

    .title-text-sub {
      font-size: 12px;
      color: #9ca3af;
    }

    .nav-zone button {
      padding: 6px 12px;
      border-radius: 999px;
      border: 1px solid rgba(148, 163, 184, 0.6);
      background: rgba(15, 23, 42, 0.9);
      font-size: 11px;
      color: #e5e7eb;
      cursor: pointer;
      margin-left: 4px;
    }

    .nav-zone button:hover {
      background: rgba(30, 64, 175, 0.85);
    }

    a { text-decoration: none; }

    .main-layout {
      display: grid;
      grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.3fr);
      gap: 16px;
      margin-top: 6px;
    }

    .info-panel {
      border-radius: 16px;
      padding: 14px;
      background: radial-gradient(circle at top left, rgba(56, 189, 248, 0.12), rgba(15, 23, 42, 0.98));
      border: 1px solid rgba(51, 65, 85, 0.9);
    }

    .info-title {
      font-size: 15px;
      font-weight: 600;
      margin-bottom: 4px;
    }

    .info-desc {
      font-size: 12px;
      color: #cbd5f5;
      margin-bottom: 10px;
    }

    .robot-row {
      display: flex;
      align-items: center;
      gap: 10px;
      margin-bottom: 10px;
    }

    .robot-box {
      width: 80px;
      height: 80px;
      border-radius: 18px;
      background: linear-gradient(135deg, #020617, #020617);
      border: 1px solid rgba(148, 163, 184, 0.8);
      display: flex;
      align-items: center;
      justify-content: center;
      position: relative;
    }

    .robot-face {
      width: 60px;
      height: 36px;
      border-radius: 14px;
      background: radial-gradient(circle at top, #111827, #020617);
      border: 1px solid rgba(148, 163, 184, 0.8);
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
    }

    .eye {
      width: 11px;
      height: 11px;
      border-radius: 999px;
      background: radial-gradient(circle, #22c55e, #15803d);
      box-shadow: 0 0 8px rgba(34, 197, 94, 1);
    }

    .robot-mouth {
      position: absolute;
      bottom: 8px;
      left: 50%;
      transform: translateX(-50%);
      width: 30px;
      height: 4px;
      border-radius: 999px;
      background: linear-gradient(90deg, #22c55e, #38bdf8);
      opacity: 0.8;
    }

    .robot-text-main {
      font-size: 12px;
      font-weight: 500;
      margin-bottom: 2px;
    }

    .robot-text-sub {
      font-size: 11px;
      color: #9ca3af;
    }

    .chips {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 4px;
    }

    .chip {
      font-size: 11px;
      padding: 3px 8px;
      border-radius: 999px;
      border: 1px solid rgba(148, 163, 184, 0.6);
      background: rgba(15, 23, 42, 0.95);
      color: #e5e7eb;
    }

    .footer-small {
      margin-top: 10px;
      font-size: 10px;
      color: #6b7280;
    }

    .right-panel {
      border-radius: 16px;
      padding: 14px;
      background: radial-gradient(circle at top right, rgba(129,140,248,0.18), rgba(15,23,42,0.96));
      border: 1px solid rgba(51, 65, 85, 0.9);
    }

    label {
      font-size: 13px;
      font-weight: 500;
      display: block;
      margin-bottom: 4px;
    }

    .hint {
      font-size: 11px;
      color: #9ca3af;
      margin-bottom: 6px;
    }

    textarea {
      width: 100%;
      min-height: 150px;
      padding: 9px;
      border-radius: 12px;
      border: 1px solid rgba(75, 85, 99, 0.9);
      background: rgba(15, 23, 42, 0.96);
      color: #e5e7eb;
      resize: vertical;
      font-family: "JetBrains Mono", Consolas, "Courier New", monospace;
      font-size: 13px;
    }

    textarea:focus {
      outline: none;
      border-color: #38bdf8;
      box-shadow: 0 0 0 1px rgba(56,189,248,0.7);
    }

    .btn-row {
      display: flex;
      align-items: center;
      gap: 8px;
      margin-top: 8px;
      flex-wrap: wrap;
    }

    button {
      padding: 9px 16px;
      border-radius: 999px;
      border: none;
      font-weight: 600;
      font-size: 12px;
      letter-spacing: 0.03em;
      text-transform: uppercase;
      cursor: pointer;
      background: linear-gradient(135deg, #38bdf8, #6366f1);
      color: #020617;
      box-shadow: 0 8px 18px rgba(37,99,235,0.7);
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }

    button:hover {
      filter: brightness(1.04);
      transform: translateY(-1px);
    }

    .btn-spark {
      width: 6px;
      height: 6px;
      border-radius: 999px;
      background: radial-gradient(circle, #facc15, #f97316);
    }

    .example-box {
      margin-top: 8px;
      padding: 8px 10px;
      border-radius: 10px;
      background: rgba(15, 23, 42, 0.92);
      border: 1px dashed rgba(75, 85, 99, 0.9);
      font-size: 11px;
      color: #cbd5f5;
    }

    .example-box code {
      display: block;
      white-space: pre;
      font-family: "JetBrains Mono", Consolas, "Courier New", monospace;
      font-size: 11px;
      margin-top: 3px;
    }

    .result-card {
      margin-top: 12px;
      padding: 10px;
      border-radius: 14px;
      background: radial-gradient(circle at top left, rgba(56,189,248,0.18), rgba(15,23,42,0.98));
      border: 1px solid rgba(148,163,184,0.7);
      box-shadow: 0 10px 25px rgba(15,23,42,0.9);
      font-size: 12px;
    }

    .result-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 6px;
    }

    .result-type {
      font-weight: 600;
      font-size: 13px;
    }

    .result-tag {
      font-size: 11px;
      padding: 3px 8px;
      border-radius: 999px;
      background: rgba(15,23,42,0.95);
      border: 1px solid rgba(34,197,94,0.7);
      color: #bbf7d0;
      white-space: nowrap;
    }

    .result-sub {
      font-size: 11px;
      color: #cbd5f5;
    }

    .explanation-section-title {
      margin-top: 6px;
      font-size: 12px;
      font-weight: 600;
    }

    .explanation-list {
      margin-top: 4px;
      padding-left: 16px;
      max-height: 220px;
      overflow-y: auto;
      font-size: 11px;
    }

    .explanation-list li {
      margin-bottom: 3px;
    }

    .footer-note {
      margin-top: 8px;
      font-size: 10px;
      color: #9ca3af;
    }

    .pdf-form {
      margin-top: 8px;
    }

    .pdf-form button {
      background: linear-gradient(135deg, #22c55e, #16a34a);
      box-shadow: 0 8px 18px rgba(22,163,74,0.7);
    }

    @media (max-width: 900px) {
      .main-layout {
        grid-template-columns: minmax(0, 1fr);
      }
    }
  </style>
</head>
<body>
  <div class="page-container">
    <div class="top-bar">
      <div class="title-zone">
        <div class="logo-circle">
          <div class="logo-dot"></div>
        </div>
        <div>
          <div class="title-text-main">Chomsky Classifier AI</div>
          <div class="title-text-sub">Analizador visual de gramáticas formales</div>
        </div>
      </div>

      {{ nav|safe }}
    </div>

    <div class="main-layout">
      <div class="info-panel">
        <div class="info-title">Analizador de Gramáticas</div>
        <div class="info-desc">
          Escribe una gramática usando una producción por línea. El sistema revisa cada regla
          y determina si la gramática es Tipo 3, 2, 1 o 0 según la Jerarquía de Chomsky.
        </div>

        <div class="robot-row">
          <div class="robot-box">
            <div class="robot-face">
              <div class="eye"></div>
              <div class="eye"></div>
            </div>
            <div class="robot-mouth"></div>
          </div>
          <div>
            <div class="robot-text-main">Modo explicativo activado</div>
            <div class="robot-text-sub">
              Para cada producción se indica qué propiedad cumple o rompe
              y cómo afecta a cada tipo de gramática.
            </div>
          </div>
        </div>

        <div class="chips">
          <div class="chip">Tipo 3 · Regular</div>
          <div class="chip">Tipo 2 · Libre de contexto</div>
          <div class="chip">Tipo 1 · Sensible al contexto</div>
          <div class="chip">Tipo 0 · Rec. enumerable</div>
        </div>

        <div class="footer-small">
          Tip: empieza con algo simple como S → aSb | ab para probar el flujo.
        </div>
      </div>

      <div class="right-panel">
        <form method="post">
          <label for="grammar">Gramática de entrada</label>
          <div class="hint">
            Usa "->" o "→" y separa alternativas con "|".
          </div>
          <textarea id="grammar" name="grammar" placeholder="Ejemplo:
S -> aSb
S -> ab
A -> aA | b
">{{ grammar_text|default("") }}</textarea>

          <div class="btn-row">
            <button type="submit">
              <span class="btn-spark"></span>
              Analizar y clasificar
            </button>
          </div>
        </form>

        <div class="example-box">
          Ejemplo rápido:
          <code>S -> aSb
S -> ab</code>
        </div>

        {% if result %}
        <div class="result-card">
          <div class="result-header">
            <div>
              <div class="result-type">{{ result }}</div>
              <div class="result-sub">Explicación generada a partir de todas las producciones.</div>
            </div>
            <div class="result-tag">Clasificación final</div>
          </div>

          <div class="explanation-section-title">Traza de razonamiento</div>
          <ul class="explanation-list">
            {% for line in explanation %}
              <li>{{ line }}</li>
            {% endfor %}
          </ul>

          <div class="footer-note">
            Recuerda: Tipo 3 ⊆ Tipo 2 ⊆ Tipo 1 ⊆ Tipo 0.
            Mientras más bajo el tipo, más estrictas son las reglas.
          </div>

          <form class="pdf-form" action="/pdf-reporte" method="post" target="_blank">
            <input type="hidden" name="grammar_for_pdf" value="{{ grammar_text|e }}">
            <button type="submit">
              <span class="btn-spark"></span>
              Generar reporte en PDF
            </button>
          </form>
        </div>
        {% endif %}
      </div>
    </div>
  </div>
</body>
</html>
"""

# -------- 3.2 Modo tutor --------
TUTOR_TEMPLATE = """
<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <title>Modo tutor · Chomsky Classifier AI</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: radial-gradient(circle at top, #0f172a 0, #020617 55%, #000 100%);
      color: #e5e7eb;
      min-height: 100vh;
      display: flex;
      justify-content: center;
      padding: 20px;
    }
    .shell {
      width: 100%;
      max-width: 1000px;
      background: rgba(15, 23, 42, 0.98);
      border-radius: 22px;
      border: 1px solid rgba(148, 163, 184, 0.35);
      box-shadow: 0 18px 60px rgba(15, 23, 42, 0.9);
      padding: 18px 20px 20px;
    }
    .top-bar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 1px solid rgba(30, 64, 175, 0.6);
      padding-bottom: 8px;
      margin-bottom: 10px;
    }
    h1 {
      margin: 0;
      font-size: 20px;
    }
    p {
      font-size: 13px;
      color: #e5e7eb;
    }
    .nav-zone button {
      padding: 6px 12px;
      border-radius: 999px;
      border: 1px solid rgba(148, 163, 184, 0.6);
      background: rgba(15, 23, 42, 0.9);
      font-size: 11px;
      color: #e5e7eb;
      cursor: pointer;
      margin-left: 4px;
    }
    .nav-zone button:hover {
      background: rgba(30, 64, 175, 0.85);
    }
    .layout {
      display: grid;
      grid-template-columns: minmax(0, 1.1fr) minmax(0, 1.1fr);
      gap: 16px;
    }
    .theory-panel, .tutor-panel {
      border-radius: 16px;
      padding: 12px;
      border: 1px solid rgba(51,65,85,0.9);
      background: rgba(15,23,42,0.95);
    }
    h2 {
      font-size: 15px;
      margin: 0 0 6px 0;
    }
    .type-card {
      border-radius: 12px;
      padding: 8px 10px;
      border: 1px solid rgba(148,163,184,0.6);
      background: rgba(15,23,42,0.9);
      font-size: 12px;
      margin-bottom: 8px;
    }
    .type-title {
      font-weight: 600;
      margin-bottom: 3px;
    }
    textarea {
      width: 100%;
      min-height: 150px;
      padding: 9px;
      border-radius: 12px;
      border: 1px solid rgba(75, 85, 99, 0.9);
      background: rgba(15, 23, 42, 0.96);
      color: #e5e7eb;
      resize: vertical;
      font-family: "JetBrains Mono", Consolas, "Courier New", monospace;
      font-size: 13px;
    }
    textarea:focus {
      outline: none;
      border-color: #38bdf8;
      box-shadow: 0 0 0 1px rgba(56,189,248,0.7);
    }
    label {
      font-size: 13px;
      font-weight: 500;
      display: block;
      margin-bottom: 4px;
    }
    .hint {
      font-size: 11px;
      color: #9ca3af;
      margin-bottom: 6px;
    }
    button {
      margin-top: 8px;
      padding: 8px 16px;
      border-radius: 999px;
      border: none;
      font-weight: 600;
      font-size: 12px;
      letter-spacing: 0.03em;
      text-transform: uppercase;
      cursor: pointer;
      background: linear-gradient(135deg, #38bdf8, #6366f1);
      color: #020617;
      box-shadow: 0 8px 18px rgba(37,99,235,0.7);
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    ul {
      font-size: 12px;
      padding-left: 16px;
      max-height: 230px;
      overflow-y: auto;
      margin-top: 6px;
    }
    li { margin-bottom: 3px; }
    .small-note {
      margin-top: 6px;
      font-size: 11px;
      color: #9ca3af;
    }
    @media (max-width: 900px) {
      .layout {
        grid-template-columns: minmax(0, 1fr);
      }
    }
  </style>
</head>
<body>
  <div class="shell">
    <div class="top-bar">
      <div>
        <h1>Modo tutor</h1>
        <p>Revisa la teoría y ve cómo se justifica la clasificación de tu gramática.</p>
      </div>
      {{ nav|safe }}
    </div>

    <div class="layout">
      <div class="theory-panel">
        <h2>Resumen de la Jerarquía de Chomsky</h2>
        <div class="type-card">
          <div class="type-title">Tipo 3 · Regular</div>
          <div>Producciones de la forma A → a, A → aB o A → Ba, con A,B no terminales y a terminal.</div>
        </div>
        <div class="type-card">
          <div class="type-title">Tipo 2 · Libre de Contexto</div>
          <div>Cada producción es A → α, donde A es un único no terminal.</div>
        </div>
        <div class="type-card">
          <div class="type-title">Tipo 1 · Sensible al Contexto</div>
          <div>No hay producciones acortadoras: |RHS| ≥ |LHS|, salvo el caso especial S → ε.</div>
        </div>
        <div class="type-card">
          <div class="type-title">Tipo 0 · Rec. enumerable</div>
          <div>La más general: solo se requiere al menos un no terminal en el lado izquierdo.</div>
        </div>
      </div>

      <div class="tutor-panel">
        <form method="post">
          <label for="grammar">Gramática (modo tutor)</label>
          <div class="hint">Escribe tu gramática y revisa cómo se justifican los tipos.</div>
          <textarea id="grammar" name="grammar" placeholder="Ejemplo:
S -> aSb
S -> ab">{{ grammar_text|default("") }}</textarea>
          <button type="submit">Analizar en modo tutor</button>
        </form>

        {% if result %}
          <p><strong>Tipo detectado:</strong> {{ result }}</p>
          <ul>
            {% for line in explanation %}
              <li>{{ line }}</li>
            {% endfor %}
          </ul>
          <div class="small-note">
            Consejo: compara la explicación con las definiciones de cada tipo para estudiar.
          </div>
        {% endif %}
      </div>
    </div>
  </div>
</body>
</html>
"""

# -------- 3.3 Comparador --------
COMPARE_TEMPLATE = """
<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <title>Comparador de gramáticas · Chomsky Classifier AI</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: radial-gradient(circle at top, #020617 0, #0f172a 55%, #000 100%);
      color: #e5e7eb;
      min-height: 100vh;
      display: flex;
      justify-content: center;
      padding: 20px;
    }
    .shell {
      width: 100%;
      max-width: 1100px;
      background: rgba(15, 23, 42, 0.98);
      border-radius: 22px;
      border: 1px solid rgba(148, 163, 184, 0.35);
      box-shadow: 0 18px 60px rgba(15, 23, 42, 0.9);
      padding: 18px 20px 20px;
    }
    .top-bar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 1px solid rgba(30,64,175,0.6);
      padding-bottom: 8px;
      margin-bottom: 10px;
    }
    h1 { margin: 0; font-size: 20px; }
    p { font-size: 13px; color: #e5e7eb; }
    .nav-zone button {
      padding: 6px 12px;
      border-radius: 999px;
      border: 1px solid rgba(148, 163, 184, 0.6);
      background: rgba(15, 23, 42, 0.9);
      font-size: 11px;
      color: #e5e7eb;
      cursor: pointer;
      margin-left: 4px;
    }
    .nav-zone button:hover {
      background: rgba(30, 64, 175, 0.85);
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 16px;
      margin-top: 10px;
    }
    label {
      font-size: 13px;
      font-weight: 500;
      display: block;
      margin-bottom: 4px;
    }
    textarea {
      width: 100%;
      min-height: 150px;
      padding: 9px;
      border-radius: 12px;
      border: 1px solid rgba(75, 85, 99, 0.9);
      background: rgba(15, 23, 42, 0.96);
      color: #e5e7eb;
      resize: vertical;
      font-family: "JetBrains Mono", Consolas, "Courier New", monospace;
      font-size: 13px;
    }
    textarea:focus {
      outline: none;
      border-color: #38bdf8;
      box-shadow: 0 0 0 1px rgba(56,189,248,0.7);
    }
    button {
      margin-top: 8px;
      padding: 9px 16px;
      border-radius: 999px;
      border: none;
      font-weight: 600;
      font-size: 12px;
      letter-spacing: 0.03em;
      text-transform: uppercase;
      cursor: pointer;
      background: linear-gradient(135deg, #38bdf8, #6366f1);
      color: #020617;
      box-shadow: 0 8px 18px rgba(37,99,235,0.7);
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    .results {
      margin-top: 16px;
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }
    .result-card {
      padding: 10px;
      border-radius: 16px;
      background: radial-gradient(circle at top left, rgba(56,189,248,0.18), rgba(15,23,42,0.95));
      border: 1px solid rgba(148,163,184,0.7);
      max-height: 230px;
      overflow-y: auto;
      font-size: 11px;
    }
    .result-title {
      font-weight: 600;
      margin-bottom: 4px;
    }
    .comparison-summary {
      margin-top: 14px;
      padding: 10px;
      border-radius: 14px;
      border: 1px dashed rgba(148,163,184,0.7);
      background: rgba(15,23,42,0.9);
      font-size: 12px;
    }
    .small-note {
      font-size: 11px;
      color: #9ca3af;
      margin-top: 4px;
    }
    @media (max-width: 900px) {
      .grid, .results {
        grid-template-columns: minmax(0, 1fr);
      }
    }
  </style>
</head>
<body>
  <div class="shell">
    <div class="top-bar">
      <div>
        <h1>Comparador de gramáticas</h1>
        <p>Compara el tipo de dos gramáticas y ve cuál es más restrictiva.</p>
      </div>
      {{ nav|safe }}
    </div>

    <form method="post">
      <div class="grid">
        <div>
          <label for="grammar1">Gramática 1</label>
          <textarea id="grammar1" name="grammar1" placeholder="Ejemplo:
S -> aSb
S -> ab">{{ grammar1_text|default("") }}</textarea>
        </div>
        <div>
          <label for="grammar2">Gramática 2</label>
          <textarea id="grammar2" name="grammar2" placeholder="Ejemplo:
S -> aA | b
A -> a">{{ grammar2_text|default("") }}</textarea>
        </div>
      </div>
      <button type="submit">Comparar gramáticas</button>
    </form>

    {% if result1 and result2 %}
    <div class="results">
      <div class="result-card">
        <div class="result-title">Gramática 1</div>
        <p><strong>{{ result1 }}</strong></p>
        <ul>
          {% for line in explanation1 %}
            <li>{{ line }}</li>
          {% endfor %}
        </ul>
      </div>
      <div class="result-card">
        <div class="result-title">Gramática 2</div>
        <p><strong>{{ result2 }}</strong></p>
        <ul>
          {% for line in explanation2 %}
            <li>{{ line }}</li>
          {% endfor %}
        </ul>
      </div>
    </div>

    <div class="comparison-summary">
      <strong>Resumen comparativo:</strong>
      <p>{{ comparison_summary }}</p>
      <div class="small-note">
        Recuerda: Tipo 3 ⊆ Tipo 2 ⊆ Tipo 1 ⊆ Tipo 0.
      </div>
    </div>
    {% endif %}
  </div>
</body>
</html>
"""

# ===========================================
# 4. Generación de PDF
# ===========================================

def create_pdf_report(grammar_text: str, tipo: str, explanation: list) -> bytes:
    """
    Genera un PDF en memoria con:
      - Gramática de entrada
      - Tipo detectado
      - Explicación paso a paso
    """
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer)

    x_margin = 40
    y = 800

    c.setFont("Helvetica-Bold", 14)
    c.drawString(x_margin, y, "Reporte de análisis de gramática - Chomsky Classifier AI")
    y -= 30

    c.setFont("Helvetica-Bold", 12)
    c.drawString(x_margin, y, f"Clasificación: {tipo}")
    y -= 20

    c.setFont("Helvetica-Bold", 11)
    c.drawString(x_margin, y, "Gramática de entrada:")
    y -= 16

    c.setFont("Helvetica", 10)
    for line in grammar_text.splitlines():
        if y < 50:
            c.showPage()
            y = 800
            c.setFont("Helvetica", 10)
        c.drawString(x_margin, y, line)
        y -= 14

    y -= 10
    if y < 60:
        c.showPage()
        y = 800

    c.setFont("Helvetica-Bold", 11)
    c.drawString(x_margin, y, "Explicación paso a paso:")
    y -= 16

    c.setFont("Helvetica", 9)
    for line in explanation:
        if y < 50:
            c.showPage()
            y = 800
            c.setFont("Helvetica", 9)
        c.drawString(x_margin, y, line)
        y -= 12

    c.showPage()
    c.save()

    pdf_data = buffer.getvalue()
    buffer.close()
    return pdf_data


# ===========================================
# 5. Helpers para comparación
# ===========================================

def type_rank(tipo: str) -> int:
    """
    Para comparar cuál gramática es más restrictiva.
    Menor número = más restrictiva (Tipo 3).
    """
    if "Tipo 3" in tipo:
        return 1
    if "Tipo 2" in tipo:
        return 2
    if "Tipo 1" in tipo:
        return 3
    if "Tipo 0" in tipo:
        return 4
    return 99


# ===========================================
# 6. Rutas Flask
# ===========================================

@app.route("/", methods=["GET", "POST"])
def index():
    result = None
    explanation = None
    grammar_text = ""

    if request.method == "POST":
        grammar_text = request.form.get("grammar", "")
        try:
            result, explanation = classify_grammar(grammar_text)
        except Exception as e:
            result = "Error en el análisis"
            explanation = [f"Ocurrió un error al procesar la gramática:", str(e)]

    return render_template_string(
        PAGE_TEMPLATE_MAIN,
        grammar_text=grammar_text,
        result=result,
        explanation=explanation,
        nav=BASE_NAV
    )


@app.route("/tutor", methods=["GET", "POST"])
def tutor():
    result = None
    explanation = None
    grammar_text = ""

    if request.method == "POST":
        grammar_text = request.form.get("grammar", "")
        try:
            result, explanation = classify_grammar(grammar_text)
        except Exception as e:
            result = "Error en el análisis"
            explanation = [f"Ocurrió un error al procesar la gramática:", str(e)]

    return render_template_string(
        TUTOR_TEMPLATE,
        grammar_text=grammar_text,
        result=result,
        explanation=explanation,
        nav=BASE_NAV
    )


@app.route("/comparar", methods=["GET", "POST"])
def comparar():
    result1 = result2 = None
    explanation1 = explanation2 = None
    comparison_summary = ""
    grammar1_text = ""
    grammar2_text = ""

    if request.method == "POST":
        grammar1_text = request.form.get("grammar1", "")
        grammar2_text = request.form.get("grammar2", "")

        try:
            result1, explanation1 = classify_grammar(grammar1_text)
        except Exception as e:
            result1 = "Error en el análisis"
            explanation1 = [f"Ocurrió un error en la Gramática 1:", str(e)]

        try:
            result2, explanation2 = classify_grammar(grammar2_text)
        except Exception as e:
            result2 = "Error en el análisis"
            explanation2 = [f"Ocurrió un error en la Gramática 2:", str(e)]

        r1 = type_rank(result1)
        r2 = type_rank(result2)

        if r1 == r2:
            comparison_summary = "Ambas gramáticas pertenecen al mismo tipo dentro de la Jerarquía de Chomsky."
        elif r1 < r2:
            comparison_summary = "La Gramática 1 es más restrictiva (tipo más fuerte) que la Gramática 2."
        else:
            comparison_summary = "La Gramática 2 es más restrictiva (tipo más fuerte) que la Gramática 1."

    return render_template_string(
        COMPARE_TEMPLATE,
        grammar1_text=grammar1_text,
        grammar2_text=grammar2_text,
        result1=result1,
        result2=result2,
        explanation1=explanation1,
        explanation2=explanation2,
        comparison_summary=comparison_summary,
        nav=BASE_NAV
    )


@app.route("/pdf-reporte", methods=["POST"])
def pdf_reporte():
    grammar_text = request.form.get("grammar_for_pdf", "")
    if not grammar_text.strip():
        tipo = "Sin datos"
        explanation = ["No se proporcionó gramática para analizar."]
    else:
        try:
            tipo, explanation = classify_grammar(grammar_text)
        except Exception as e:
            tipo = "Error en el análisis"
            explanation = [f"Ocurrió un error al procesar la gramática:", str(e)]

    pdf_bytes = create_pdf_report(grammar_text, tipo, explanation)

    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name="reporte_gramatica.pdf"
    )


# ===========================================
# 7. Main
# ===========================================

if __name__ == "__main__":
    app.run(debug=True)
