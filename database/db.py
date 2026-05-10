import sys
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from database.models import Base

APP_DATA = os.path.join(os.path.expanduser("~"), "LabVision")
os.makedirs(APP_DATA, exist_ok=True)
DB_PATH = os.path.join(APP_DATA, "labvision.db")

engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
