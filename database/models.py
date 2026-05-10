from sqlalchemy import Column, Integer, Text, Date, DateTime, Float, ForeignKey, String
from sqlalchemy.orm import declarative_base
from datetime import datetime

Base = declarative_base()


class Paciente(Base):
    __tablename__ = "pacientes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    nome = Column(Text, nullable=False)
    data_nasc = Column(Date, nullable=True)
    sexo = Column(Text, nullable=True)
    observacoes = Column(Text, nullable=True)
    criado_em = Column(DateTime, default=datetime.utcnow)


class Analise(Base):
    __tablename__ = "analises"

    id = Column(Integer, primary_key=True, autoincrement=True)
    paciente_id = Column(Integer, ForeignKey("pacientes.id"), nullable=True)
    imagem_path = Column(Text, nullable=True)
    imagem_thumb = Column(Text, nullable=True)
    diagnostico = Column(Text, nullable=True)
    confianca = Column(Float, nullable=True)
    scores = Column(Text, nullable=True)
    cor_hex = Column(Text, nullable=True)
    qualidade = Column(Text, nullable=True)
    mensagem = Column(Text, nullable=True)
    criado_em = Column(DateTime, default=datetime.utcnow)
    sessao_id = Column(Text, nullable=True)
    mean_hsv  = Column(Text, nullable=True)   # JSON {"h":…,"s":…,"v":…}


class AmostraTreinamento(Base):
    """
    Each row = one confirmed/corrected diagnosis.
    Accumulates labeled data for RandomForest retraining.
    """
    __tablename__ = "amostras_treinamento"

    id                     = Column(Integer, primary_key=True, autoincrement=True)
    analise_id             = Column(Integer, ForeignKey("analises.id"), nullable=True)
    h                      = Column(Integer, nullable=False)
    s                      = Column(Integer, nullable=False)
    v                      = Column(Integer, nullable=False)
    r                      = Column(Integer, nullable=False)
    g                      = Column(Integer, nullable=False)
    b                      = Column(Integer, nullable=False)
    diagnostico_auto       = Column(Text, nullable=False)
    confianca_auto         = Column(Float, nullable=True)
    diagnostico_confirmado = Column(Text, nullable=False)
    criado_em              = Column(DateTime, default=datetime.utcnow)
