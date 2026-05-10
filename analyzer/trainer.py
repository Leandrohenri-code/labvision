"""
RandomForest trainer for plasma colour classification.

Flow:
  1. Feedback collected via /api/feedback endpoint
  2. Stored in `amostras_treinamento` table
  3. retrain() called automatically every RETRAIN_EVERY new confirmed samples
     (minimum MIN_SAMPLES_PER_CLASS per class required)
  4. Model saved as ~/LabVision/model.pkl
  5. classifier.py loads the model at runtime; falls back to rule-based scoring
     when model is absent or has too few classes.
"""

import os
import json
import pickle
import logging
from typing import Optional

import numpy as np

APP_DATA   = os.path.join(os.path.expanduser("~"), "LabVision")
MODEL_PATH = os.path.join(APP_DATA, "model.pkl")
META_PATH  = os.path.join(APP_DATA, "model_meta.json")

MIN_SAMPLES_PER_CLASS = 10   # minimum per class to include it in training
RETRAIN_EVERY         = 5    # retrain after every N new confirmed samples

log = logging.getLogger(__name__)


# ── Load / save ───────────────────────────────────────────────────────────

def load_model() -> Optional[object]:
    """Return trained RandomForestClassifier or None."""
    if not os.path.exists(MODEL_PATH):
        return None
    try:
        with open(MODEL_PATH, "rb") as f:
            return pickle.load(f)
    except Exception as e:
        log.warning("Erro ao carregar model.pkl: %s", e)
        return None


def load_meta() -> dict:
    if not os.path.exists(META_PATH):
        return {}
    try:
        with open(META_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save(clf, classes: list, total: int):
    os.makedirs(APP_DATA, exist_ok=True)
    with open(MODEL_PATH, "wb") as f:
        pickle.dump(clf, f)
    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump({"classes": classes, "total_amostras": total}, f, ensure_ascii=False)
    log.info("Modelo salvo: %d amostras, classes=%s", total, classes)


# ── Feature extraction ────────────────────────────────────────────────────

def build_features(h: int, s: int, v: int, r: int, g: int, b: int) -> list:
    """
    Extrai 7 features (6 canais de cor + 1 derivada) para o classificador.
    Lógica de negócio omitida intencionalmente — produto comercial ativo.
    """
    # Lógica de negócio omitida intencionalmente — produto comercial ativo
    raise NotImplementedError


# ── Training ──────────────────────────────────────────────────────────────

def retrain(db) -> dict:
    """
    Retreina o RandomForest a partir de todas as linhas em amostras_treinamento.

    Returns:
        {"ok": bool, "msg": str, "classes": list, "total": int, "distribuicao": dict}
    """
    # Lógica de negócio omitida intencionalmente — produto comercial ativo
    raise NotImplementedError


# ── Predict using trained model ───────────────────────────────────────────

def predict(h: int, s: int, v: int, r: int, g: int, b: int) -> Optional[dict]:
    """
    Retorna {"diagnostico": str, "confianca": float, "scores": dict} ou None.
    None indica fallback para o scorer baseado em regras.
    """
    clf = load_model()
    if clf is None:
        return None

    feats = np.array([build_features(h, s, v, r, g, b)], dtype=float)
    try:
        classes   = list(clf.classes_)
        proba     = clf.predict_proba(feats)[0]
        scores    = {c: round(float(p), 4) for c, p in zip(classes, proba)}
        winner    = max(scores, key=lambda k: scores[k])
        return {"diagnostico": winner, "confianca": scores[winner], "scores": scores}
    except Exception as e:
        log.warning("Erro na predição ML: %s", e)
        return None


# ── Auto-retrain trigger ──────────────────────────────────────────────────

def maybe_retrain(db) -> Optional[dict]:
    """
    Chamado após cada novo registro de feedback.
    Retreina se o total de amostras for múltiplo de RETRAIN_EVERY.
    """
    from database.models import AmostraTreinamento
    total = db.query(AmostraTreinamento).count()
    if total > 0 and total % RETRAIN_EVERY == 0:
        result = retrain(db)
        return result
    return None
