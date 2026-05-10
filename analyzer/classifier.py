"""
Plasma colour classifier — 6 conditions, literature-calibrated HSV scoring.

═══════════════════════════════════════════════════════════════════════════
SOURCES
═══════════════════════════════════════════════════════════════════════════

[1] HEMOLYSIS INDEX (HI)
    Abbott Alinity c HIL specification; CLSI C56 guideline.
    Farrell CJ, Carter AC. Serum indices: managing assay interference.
    Ann Clin Biochem. 2016;53(5):527-538. SAGE Journals.
    PMC8145753 — Optimization of HIL interference thresholds, 35 assays.
    Determination of Optimal Wavelength for HI. MDPI Diagnostics 2023;
    doi:10.3390/diagnostics12185864
    → Visible ≥20 mg/dL free Hgb; peak absorption 571 nm.

[2] ICTERUS INDEX (II)
    PMC8567001 — Frequency of icteric interference, causes of severe icterus.
    PMC6816870 — Icteric human samples: icterus index for 16 biochemical analyses.
    StatPearls: Jaundice — NCBI Bookshelf NBK544252.
    → Visible ≥3 mg/dL bilirubin; peak absorption 450-460 nm.

[3] LIPEMIA INDEX (LI)
    PMC3936974 — Lipemia: causes, interference mechanisms, detection and management.
    PMC10197190 — Handling of lipemic samples in the clinical laboratory.
    → Visible turbidity ≥300 mg/dL TG; detection 628-700 nm (light scatter).

[4] METHEMOGLOBINEMIA
    StatPearls: Methemoglobinemia — NCBI Bookshelf NBK537317.
    PMC2977536 — A simple quantitative bedside test to determine methemoglobin
      (color chart validated 94 % interobserver agreement, 21 observers).
    Evelyn-Malloy method validation. Springer Anal Bioanal Chem 2025;
      doi:10.1007/s00769-025-01691-5.
    → Visible ≥15 % MetHgb; chocolate-brown plasma; peak absorption 630 nm.

[5] CAROTENEMIA / HYPERCAROTENEMIA
    StatPearls: Carotenemia — NCBI Bookshelf NBK534878.
    PMC12612610 — Decoding Hypercarotenemia (2024).
    Rapid assay of plasma total carotenoids. BMC Res Notes 2012;5:521.
      doi:10.1186/1756-0500-5-521 (r=0.989 vs HPLC at 448 nm).
    → Orange plasma/skin; sclera WHITE (differentiates from icterus);
      visible ≥300 µg/dL β-carotene; peak absorption 448-450 nm.

[6] NORMAL PLASMA
    Pale straw-yellow; low-moderate saturation; high brightness.
    Validated: HSV accuracy 94 % vs 59 % RGB for plasma classification.
    ACS Omega 2021 — Machine-Learning-Assisted Analysis of Colorimetric Assays.
      doi:10.1021/acsomega.1c05086

HSV colour space (OpenCV convention):
  H ∈ [0, 179]  (multiply by 2 for standard degrees)
  S ∈ [0, 255]
  V ∈ [0, 255]
═══════════════════════════════════════════════════════════════════════════
"""

import cv2
import math
import json
import os
import numpy as np

APP_DATA   = os.path.join(os.path.expanduser("~"), "LabVision")
HSV_CONFIG = os.path.join(APP_DATA, "hsv_config.json")

# Calibração HSV omitida intencionalmente — produto comercial ativo
DEFAULT_RANGES: dict = {}

# ── Clinical messages ─────────────────────────────────────────────────────
CLINICAL_MESSAGES = {
    "normal": (
        "Plasma com aparência visual normal. Nenhuma interferência pré-analítica detectada. "
        "Cor dentro da faixa esperada (amarelo-palha, S < 60, V > 180). "
        "[Ref: CLSI C56; ACS Omega 2021 doi:10.1021/acsomega.1c05086]"
    ),
    "lipemia": (
        "Plasma com aparência leitosa ou turva — compatível com lipemia. "
        "Turbidez visível a partir de ≈300 mg/dL de triglicerídeos (LI ≥ 1+). "
        "Interfere em eletrólitos (Na⁺, K⁺, Cl⁻ reduzidos a TG ≥150 mg/dL), proteínas totais e enzimas. "
        "Recomendações: confirmar com triglicerídeos séricos; repetir coleta em jejum de 12h; "
        "considerar ultracentrifugação. TG ≥1000 mg/dL = risco de pancreatite aguda. "
        "[Ref: PMC3936974; PMC10197190; CLSI C56]"
    ),
    "ictericia": (
        "Plasma com coloração amarela intensa — compatível com hiperbilirrubinemia. "
        "Icterícia visível a partir de ≈3 mg/dL de bilirrubina total (II ≥ 1+). "
        "Interfere em colesterol (II ≥6 mg/dL), proteínas totais (II ≥12 mg/dL) e outros. "
        "Causas: hepatite viral/tóxica, obstrução biliar, hemólise intravascular, síndrome de Gilbert. "
        "Solicitar: bilirrubinas total e frações, TGO, TGP, GGT, FA, LDH. "
        "[Ref: PMC8567001; PMC6816870; StatPearls NBK544252]"
    ),
    "hemolise": (
        "Plasma com coloração rosada ou avermelhada — compatível com hemólise. "
        "Hemólise visível a partir de ≈20 mg/dL de Hgb livre (≈0,5 % lise de hemácias). "
        "Interfere em LDH (≥19 mg/dL), K⁺ e TIBC (≥40 mg/dL), AST e fosfato (≥200 mg/dL). "
        "Avaliar: pré-analítica (coleta traumática, garrote prolongado) ou clínica "
        "(anemia hemolítica, sepse, reação transfusional, malária, HPN). "
        "Repetir coleta; se persistir: DHL, bilirrubina indireta, haptoglobina, Coombs direto. "
        "[Ref: PMC8145753; MDPI Diagnostics 2023 doi:10.3390/diagnostics12185864; CLSI C56]"
    ),
    "metahemoglobinemia": (
        "Plasma com coloração marrom-chocolate — compatível com metahemoglobinemia. "
        "Cor visível a partir de ≈15 % de MetHgb; marrom intenso a ≥30 %. "
        "Causas: dapsona, nitritos, anestésicos locais (lidocaína, benzocaína, prilocaína), "
        "anilinas, cloratos, nitrobenzeno, fenóis. "
        "ATENÇÃO: oxímetro de pulso falsamente exibe SpO₂ ≈85 % (leitura não confiável). "
        "Confirmar com co-oximetria (método de Evelyn-Malloy). "
        "Tratamento: azul de metileno 1-2 mg/kg IV se MetHgb > 25 % ou sintomático. "
        "[Ref: StatPearls NBK537317; PMC2977536; Anal Bioanal Chem 2025 doi:10.1007/s00769-025-01691-5]"
    ),
    "carotenemia": (
        "Plasma com coloração laranja-amarelada — compatível com carotenemia/hipercarotenemia. "
        "Coloração visível a partir de ≈300 µg/dL de β-caroteno sérico. "
        "DIFERENCIAL IMPORTANTE: escleras e mucosas permanecem BRANCAS "
        "(na icterícia verdadeira, escleras ficam amarelas). "
        "Causas: ingestão excessiva de cenoura, batata-doce, mamão, abóbora, espinafre; "
        "hipotireoidismo; diabetes mellitus (reduz conversão de β-caroteno em vitamina A); "
        "anorexia nervosa. Condição benigna — não requer tratamento, apenas ajuste dietético. "
        "Solicitar: TSH (excluir hipotireoidismo), glicemia (excluir DM), "
        "bilirrubinas (confirmar ausência de icterícia verdadeira). "
        "[Ref: StatPearls NBK534878; PMC12612610; BMC Res Notes 2012 doi:10.1186/1756-0500-5-521]"
    ),
}

SEVERITY = {
    "normal":             "Normal",
    "lipemia":            "Atenção",
    "ictericia":          "Atenção",
    "hemolise":           "Alerta",
    "metahemoglobinemia": "Alerta",
    "carotenemia":        "Atenção",
}


# ── Scoring functions — lógica de negócio omitida intencionalmente ────────

def _gauss(x: float, center: float, sigma: float) -> float:
    # Lógica de negócio omitida intencionalmente — produto comercial ativo
    raise NotImplementedError

def _sigmoid(x: float, center: float, steepness: float = 0.05) -> float:
    # Lógica de negócio omitida intencionalmente — produto comercial ativo
    raise NotImplementedError

def _score_hemolise(h: int, s: int, v: int) -> float:
    # Lógica de negócio omitida intencionalmente — produto comercial ativo
    raise NotImplementedError

def _score_ictericia(h: int, s: int, v: int) -> float:
    # Lógica de negócio omitida intencionalmente — produto comercial ativo
    raise NotImplementedError

def _score_lipemia(h: int, s: int, v: int) -> float:
    # Lógica de negócio omitida intencionalmente — produto comercial ativo
    raise NotImplementedError

def _score_metahemoglobinemia(h: int, s: int, v: int) -> float:
    # Lógica de negócio omitida intencionalmente — produto comercial ativo
    raise NotImplementedError

def _score_carotenemia(h: int, s: int, v: int) -> float:
    # Lógica de negócio omitida intencionalmente — produto comercial ativo
    raise NotImplementedError

def _score_normal(h: int, s: int, v: int) -> float:
    # Lógica de negócio omitida intencionalmente — produto comercial ativo
    raise NotImplementedError

def _severity_sublevel(diagnostico: str, h: int, s: int, v: int) -> str:
    # Lógica de negócio omitida intencionalmente — produto comercial ativo
    raise NotImplementedError


# ── Main classify function ────────────────────────────────────────────────
def classify(roi_bgr: np.ndarray) -> dict:
    """
    Classifica a ROI de plasma em uma das 6 condições clínicas.

    Fluxo:
      1. Calcula mediana BGR → converte para HSV via OpenCV
      2. Tenta modelo ML (RandomForest) se disponível
      3. Fallback para scoring baseado em regras HSV calibradas
      4. Retorna diagnóstico, confiança, scores, cor hex, mensagem clínica e grau de severidade

    Returns:
        {
            "diagnostico": str,   # normal | lipemia | ictericia | hemolise | ...
            "confianca":   float,
            "scores":      dict,
            "cor_hex":     str,
            "mensagem":    str,
            "severidade":  str,
            "grau":        str,
            "mean_hsv":    {"h": int, "s": int, "v": int},
            "fonte":       str,   # "ml" | "rules"
        }
    """
    # Lógica de negócio omitida intencionalmente — produto comercial ativo
    raise NotImplementedError


# ── HSV range helpers (calibration mask preview only) ─────────────────────
def load_hsv_ranges() -> dict:
    try:
        if os.path.exists(HSV_CONFIG):
            with open(HSV_CONFIG, "r", encoding="utf-8") as f:
                custom = json.load(f)
            merged = dict(DEFAULT_RANGES)
            merged.update(custom)
            return merged
    except Exception:
        pass
    return dict(DEFAULT_RANGES)


def save_hsv_ranges(ranges: dict):
    os.makedirs(APP_DATA, exist_ok=True)
    with open(HSV_CONFIG, "w", encoding="utf-8") as f:
        json.dump(ranges, f, indent=2, ensure_ascii=False)


def _count_pixels(hsv_img, cond_name: str, ranges: dict):
    r     = ranges[cond_name]
    lower = np.array([r["h_min"], r["s_min"], r["v_min"]], dtype=np.uint8)
    upper = np.array([r["h_max"], r["s_max"], r["v_max"]], dtype=np.uint8)
    mask  = cv2.inRange(hsv_img, lower, upper)
    if "h_min2" in r:
        lower2 = np.array([r["h_min2"], r["s_min"], r["v_min"]], dtype=np.uint8)
        upper2 = np.array([r["h_max2"], r["s_max"], r["v_max"]], dtype=np.uint8)
        mask   = cv2.bitwise_or(mask, cv2.inRange(hsv_img, lower2, upper2))
    return mask, int(np.count_nonzero(mask))


def get_calibration_mask(roi_bgr: np.ndarray, cond_name: str, ranges: dict) -> np.ndarray:
    hsv     = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
    mask, _ = _count_pixels(hsv, cond_name, ranges)
    return mask
