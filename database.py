import os
from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, DateTime, Float
from sqlalchemy.orm import declarative_base, relationship, sessionmaker
from datetime import datetime

Base = declarative_base()

class District(Base):
    __tablename__ = 'districts'
    id = Column(Integer, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    microdistricts = relationship("Microdistrict", back_populates="district")

class Microdistrict(Base):
    __tablename__ = 'microdistricts'
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    district_id = Column(Integer, ForeignKey('districts.id'))
    district = relationship("District", back_populates="microdistricts")

class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True)
    telegram_id = Column(String, unique=True, nullable=False)
    role = Column(String, nullable=False)  # 'citizen', 'employee'

    # For citizens
    district_id = Column(Integer, ForeignKey('districts.id'), nullable=True)
    microdistrict_id = Column(Integer, ForeignKey('microdistricts.id'), nullable=True)

    # For 'Other' location
    custom_location = Column(String, nullable=True)

    reports = relationship("Report", back_populates="user")
    district = relationship("District")
    microdistrict = relationship("Microdistrict")

class Report(Base):
    __tablename__ = 'reports'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'))
    description = Column(String, nullable=False)
    status = Column(String, default='new')  # 'new', 'in_work', 'resolved'
    priority = Column(String, default='normal')  # 'low', 'normal', 'critical'
    created_at = Column(DateTime, default=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)  # Время закрытия заявки
    rating = Column(Integer, nullable=True)  # Оценка пользователя (1-5)

    # ── GIS: координаты инцидента (Этап 2 диплома) ────────────────────────
    # Заполняются автоматически на основе района пользователя
    # или вручную при подаче заявки с координатами
    lat = Column(Float, nullable=True)
    lon = Column(Float, nullable=True)

    cluster_id = Column(Integer, nullable=True)

    user = relationship("User", back_populates="reports")

class PlannedOutage(Base):
    __tablename__ = 'planned_outages'
    id = Column(Integer, primary_key=True)
    district_id = Column(Integer, ForeignKey('districts.id'), nullable=False)
    description = Column(String, nullable=False)
    scheduled_for = Column(DateTime, nullable=False)
    is_sent = Column(Integer, default=0)  # 0: Pending, 1: Sent

    district = relationship("District")

# ── Database setup ────────────────────────────────────────────────────────────
_DATABASE_URL = os.environ.get('DATABASE_URL', 'sqlite:///alertbot.db')
engine = create_engine(_DATABASE_URL)
Session = sessionmaker(bind=engine)

def init_db():
    Base.metadata.create_all(engine)
