import sys
import os
import uuid
import json
import base64
import threading
import webbrowser
import time
from datetime import datetime, date
from typing import Optional

import cv2
import numpy as np
from contextlib import asynccontextmanager
from fastapi import FastAPI, File, UploadFile, Depends, HTTPException, Cookie, Form, Request
from fastapi.responses import (
    HTMLResponse, FileResponse, JSONResponse, Response, StreamingResponse
)
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session
import uvicorn

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
APP_DATA = os.path.join(os.path.expanduser("~"), "LabVision")
UPLOAD_DIR = os.path.join(APP_DATA, "uploads")
DB_PATH = os.path.join(APP_DATA, "labvision.db")
HSV_CONFIG = os.path.join(APP_DATA, "hsv_config.json")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# ── Local imports ──────────────────────────────────────────────────────────────
sys.path.insert(0, BASE_DIR)
from database.db import init_db, get_db, SessionLocal
from database.models import Paciente, Analise, AmostraTreinamento
from analyzer.classifier import classify, load_hsv_ranges, save_hsv_ranges
from analyzer.detector import detect_tube_roi, extract_plasma_zone, get_plasma_overlay_coords
from analyzer.quality import assess_quality
from analyzer.calibrator import preview_mask, get_current_ranges, update_ranges
from analyzer.trainer import retrain, maybe_retrain, load_meta
from reports.generator import generate_pdf, generate_txt

# ── App setup ─────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(title="LabVision", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost", "http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = os.path.join(BASE_DIR, "static")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_thumb(img_bgr: np.ndarray) -> str:
    thumb = cv2.resize(img_bgr, (80, 100))
    _, buf = cv2.imencode(".jpg", thumb, [cv2.IMWRITE_JPEG_QUALITY, 60])
    return base64.b64encode(buf).decode("utf-8")


def _decode_upload(data: bytes) -> np.ndarray:
    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Não foi possível decodificar a imagem.")
    return img


def _run_full_analysis(img_bgr: np.ndarray, paciente_id: Optional[int],
                       sessao_id: str, db: Session,
                       save_file: bool = True) -> dict:
    filename = f"{uuid.uuid4().hex}.jpg"
    img_path = os.path.join(UPLOAD_DIR, filename) if save_file else ""
    if save_file:
        cv2.imwrite(img_path, img_bgr)

    roi, _roi_info = detect_tube_roi(img_bgr)
    plasma = extract_plasma_zone(roi)
    if plasma.size == 0:
        plasma = roi

    result = classify(plasma)
    quality = assess_quality(img_bgr)
    overlay = get_plasma_overlay_coords(img_bgr)
    thumb = _make_thumb(img_bgr)

    analise = Analise(
        paciente_id=paciente_id,
        imagem_path=img_path,
        imagem_thumb=thumb,
        diagnostico=result["diagnostico"],
        confianca=result["confianca"],
        scores=json.dumps(result["scores"]),
        cor_hex=result["cor_hex"],
        qualidade=json.dumps(quality),
        mensagem=result["mensagem"],
        sessao_id=sessao_id,
        mean_hsv=json.dumps(result.get("mean_hsv", {})),
    )
    db.add(analise)
    db.commit()
    db.refresh(analise)

    return {
        "id": analise.id,
        "diagnostico": result["diagnostico"],
        "confianca": result["confianca"],
        "scores": result["scores"],
        "cor_hex": result["cor_hex"],
        "mensagem": result["mensagem"],
        "severidade": result["severidade"],
        "grau": result["grau"],
        "fonte": result.get("fonte", "rules"),
        "mean_hsv": result.get("mean_hsv", {}),
        "qualidade": quality,
        "overlay": overlay,
        "thumb": thumb,
        "criado_em": analise.criado_em.isoformat(),
    }


def _get_or_create_session(session_id: Optional[str] = None) -> str:
    if session_id:
        return session_id
    return str(uuid.uuid4())


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index():
    html_path = os.path.join(TEMPLATES_DIR, "index.html")
    with open(html_path, encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.post("/api/analyze")
async def analyze(
    file: UploadFile = File(...),
    paciente_id: Optional[int] = Form(None),
    session_id: Optional[str] = Cookie(None),
    db: Session = Depends(get_db),
):
    sessao = _get_or_create_session(session_id)
    data = await file.read()
    try:
        img = _decode_upload(data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    result = _run_full_analysis(img, paciente_id, sessao, db)
    response = JSONResponse(content=result)
    response.set_cookie("session_id", sessao, max_age=86400, samesite="lax")
    return response


@app.post("/api/quality")
async def quality(file: UploadFile = File(...)):
    data = await file.read()
    try:
        img = _decode_upload(data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return assess_quality(img)


class CaptureRequest(BaseModel):
    image: str
    paciente_id: Optional[int] = None


@app.post("/api/capture")
async def capture(
    body: CaptureRequest,
    session_id: Optional[str] = Cookie(None),
    db: Session = Depends(get_db),
):
    sessao = _get_or_create_session(session_id)
    try:
        b64 = body.image
        if "," in b64:
            b64 = b64.split(",", 1)[1]
        raw = base64.b64decode(b64)
        img = _decode_upload(raw)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Imagem inválida: {e}")

    result = _run_full_analysis(img, body.paciente_id, sessao, db)
    response = JSONResponse(content=result)
    response.set_cookie("session_id", sessao, max_age=86400, samesite="lax")
    return response


class CalibrationBody(BaseModel):
    ranges: dict


@app.get("/api/calibration")
async def get_calibration():
    return get_current_ranges()


@app.post("/api/calibration")
async def save_calibration(body: CalibrationBody):
    update_ranges(body.ranges)
    return {"ok": True}


@app.post("/api/calibration/preview")
async def calibration_preview(
    file: UploadFile = File(...),
    condition: str = Form("normal"),
    ranges: str = Form("{}"),
):
    data = await file.read()
    try:
        img = _decode_upload(data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    try:
        parsed_ranges = json.loads(ranges)
    except Exception:
        parsed_ranges = {}
    current = get_current_ranges()
    if condition in parsed_ranges:
        current[condition] = parsed_ranges[condition]
    mask_b64 = preview_mask(img, condition, current)
    return {"mask": mask_b64}


@app.get("/api/history")
async def get_history(
    session_id: Optional[str] = Cookie(None),
    db: Session = Depends(get_db),
):
    if not session_id:
        return []
    rows = (
        db.query(Analise)
        .filter(Analise.sessao_id == session_id)
        .order_by(Analise.criado_em.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": r.id,
            "diagnostico": r.diagnostico,
            "confianca": r.confianca,
            "cor_hex": r.cor_hex,
            "thumb": r.imagem_thumb,
            "criado_em": r.criado_em.isoformat() if r.criado_em else None,
            "scores": json.loads(r.scores) if r.scores else {},
            "qualidade": json.loads(r.qualidade) if r.qualidade else {},
            "mensagem": r.mensagem,
        }
        for r in rows
    ]


@app.get("/api/report/{analise_id}")
async def get_report(
    analise_id: int,
    format: str = "pdf",
    db: Session = Depends(get_db),
):
    analise = db.query(Analise).filter(Analise.id == analise_id).first()
    if not analise:
        raise HTTPException(status_code=404, detail="Análise não encontrada")

    paciente = None
    if analise.paciente_id:
        paciente = db.query(Paciente).filter(Paciente.id == analise.paciente_id).first()

    analise_dict = {
        "id": analise.id,
        "diagnostico": analise.diagnostico,
        "confianca": analise.confianca,
        "scores": analise.scores,
        "cor_hex": analise.cor_hex,
        "qualidade": analise.qualidade,
        "mensagem": analise.mensagem,
        "criado_em": analise.criado_em,
    }
    paciente_dict = None
    if paciente:
        paciente_dict = {
            "nome": paciente.nome,
            "data_nasc": str(paciente.data_nasc) if paciente.data_nasc else None,
            "sexo": paciente.sexo,
            "observacoes": paciente.observacoes,
        }

    if format == "pdf":
        pdf_bytes = generate_pdf(analise_dict, paciente_dict)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename=labvision_{analise_id}.pdf"},
        )
    else:
        txt = generate_txt(analise_dict, paciente_dict)
        return Response(
            content=txt.encode("utf-8"),
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename=labvision_{analise_id}.txt"},
        )


# ── Feedback / Training ───────────────────────────────────────────────────

class FeedbackBody(BaseModel):
    analise_id: int
    diagnostico_confirmado: str


@app.post("/api/feedback")
async def submit_feedback(body: FeedbackBody, db: Session = Depends(get_db)):
    analise = db.query(Analise).filter(Analise.id == body.analise_id).first()
    if not analise:
        raise HTTPException(status_code=404, detail="Análise não encontrada")

    hsv = {}
    if analise.mean_hsv:
        try:
            hsv = json.loads(analise.mean_hsv)
        except Exception:
            pass

    cor = analise.cor_hex or "#888888"
    r = int(cor[1:3], 16) if len(cor) == 7 else 128
    g = int(cor[3:5], 16) if len(cor) == 7 else 128
    b = int(cor[5:7], 16) if len(cor) == 7 else 128

    amostra = AmostraTreinamento(
        analise_id=analise.id,
        h=hsv.get("h", 0),
        s=hsv.get("s", 0),
        v=hsv.get("v", 0),
        r=r, g=g, b=b,
        diagnostico_auto=analise.diagnostico or "",
        confianca_auto=analise.confianca,
        diagnostico_confirmado=body.diagnostico_confirmado,
    )
    db.add(amostra)
    db.commit()

    total = db.query(AmostraTreinamento).count()
    retrain_result = maybe_retrain(db)

    return {
        "ok": True,
        "total_amostras": total,
        "retreinado": retrain_result is not None and retrain_result.get("ok"),
        "retrain_msg": retrain_result.get("msg") if retrain_result else None,
    }


@app.post("/api/train")
async def force_retrain(db: Session = Depends(get_db)):
    result = retrain(db)
    return result


@app.get("/api/train/status")
async def train_status(db: Session = Depends(get_db)):
    from collections import Counter
    rows = db.query(AmostraTreinamento).all()
    counts = Counter(r.diagnostico_confirmado for r in rows)
    meta = load_meta()
    return {
        "total_amostras": len(rows),
        "distribuicao": dict(counts),
        "modelo_ativo": meta.get("classes") is not None,
        "modelo_classes": meta.get("classes", []),
        "modelo_amostras": meta.get("total_amostras", 0),
    }


# ── Patients ──────────────────────────────────────────────────────────────────

@app.get("/api/patients")
async def list_patients(q: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(Paciente)
    if q:
        query = query.filter(Paciente.nome.ilike(f"%{q}%"))
    patients = query.order_by(Paciente.nome).all()

    result = []
    for p in patients:
        total = db.query(Analise).filter(Analise.paciente_id == p.id).count()
        last = (
            db.query(Analise)
            .filter(Analise.paciente_id == p.id)
            .order_by(Analise.criado_em.desc())
            .first()
        )
        result.append({
            "id": p.id,
            "nome": p.nome,
            "data_nasc": str(p.data_nasc) if p.data_nasc else None,
            "sexo": p.sexo,
            "observacoes": p.observacoes,
            "total_analises": total,
            "ultima_analise": last.criado_em.isoformat() if last and last.criado_em else None,
        })
    return result


class PacienteCreate(BaseModel):
    nome: str
    data_nasc: Optional[str] = None
    sexo: Optional[str] = None
    observacoes: Optional[str] = None


@app.post("/api/patients")
async def create_patient(body: PacienteCreate, db: Session = Depends(get_db)):
    data_nasc = None
    if body.data_nasc:
        try:
            data_nasc = date.fromisoformat(body.data_nasc)
        except ValueError:
            pass
    p = Paciente(nome=body.nome, data_nasc=data_nasc, sexo=body.sexo, observacoes=body.observacoes)
    db.add(p)
    db.commit()
    db.refresh(p)
    return {"id": p.id, "nome": p.nome}


@app.put("/api/patients/{patient_id}")
async def update_patient(
    patient_id: int, body: PacienteCreate, db: Session = Depends(get_db)
):
    p = db.query(Paciente).filter(Paciente.id == patient_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Paciente não encontrado")
    p.nome = body.nome
    if body.data_nasc:
        try:
            p.data_nasc = date.fromisoformat(body.data_nasc)
        except ValueError:
            pass
    p.sexo = body.sexo
    p.observacoes = body.observacoes
    db.commit()
    return {"ok": True}


@app.get("/api/patients/{patient_id}")
async def get_patient(patient_id: int, db: Session = Depends(get_db)):
    p = db.query(Paciente).filter(Paciente.id == patient_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Paciente não encontrado")
    analises = (
        db.query(Analise)
        .filter(Analise.paciente_id == patient_id)
        .order_by(Analise.criado_em.desc())
        .all()
    )
    analises_list = [
        {
            "id": a.id,
            "diagnostico": a.diagnostico,
            "confianca": a.confianca,
            "cor_hex": a.cor_hex,
            "thumb": a.imagem_thumb,
            "qualidade": json.loads(a.qualidade) if a.qualidade else {},
            "criado_em": a.criado_em.isoformat() if a.criado_em else None,
        }
        for a in analises
    ]
    return {
        "id": p.id,
        "nome": p.nome,
        "data_nasc": str(p.data_nasc) if p.data_nasc else None,
        "sexo": p.sexo,
        "observacoes": p.observacoes,
        "criado_em": p.criado_em.isoformat() if p.criado_em else None,
        "analises": analises_list,
    }


@app.get("/api/patients/{patient_id}/chart")
async def patient_chart(patient_id: int, db: Session = Depends(get_db)):
    rows = (
        db.query(Analise.diagnostico)
        .filter(Analise.paciente_id == patient_id)
        .all()
    )
    freq = {}
    for (diag,) in rows:
        if diag:
            freq[diag] = freq.get(diag, 0) + 1
    return freq


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    def _open_browser():
        time.sleep(2.5)
        webbrowser.open("http://localhost:8000")

    if getattr(sys, "frozen", False):
        threading.Thread(target=_open_browser, daemon=True).start()

    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
