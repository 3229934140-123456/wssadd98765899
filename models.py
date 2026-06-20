from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Boolean, JSON, Float
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    api_key = Column(String(64), unique=True, nullable=False)
    callback_url = Column(String(255))
    sms_mobiles = Column(JSON)
    wechat_webhook = Column(String(255))
    dingtalk_webhook = Column(String(255))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    word_packages = relationship("WordPackage", back_populates="customer", cascade="all, delete-orphan")
    alert_rules = relationship("AlertRule", back_populates="customer", cascade="all, delete-orphan")
    alerts = relationship("Alert", back_populates="customer")


class WordPackage(Base):
    __tablename__ = "word_packages"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    name = Column(String(100), nullable=False)
    package_type = Column(String(20), nullable=False)
    notification_level = Column(String(20), default="normal")
    weight_multiplier = Column(Float, default=1.0)
    is_enabled = Column(Boolean, default=True)
    description = Column(String(255))
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime)

    customer = relationship("Customer", back_populates="word_packages")
    sensitive_words = relationship("SensitiveWord", back_populates="word_package", cascade="all, delete-orphan")


class SensitiveWord(Base):
    __tablename__ = "sensitive_words"

    id = Column(Integer, primary_key=True, index=True)
    word_package_id = Column(Integer, ForeignKey("word_packages.id"), nullable=False)
    word = Column(String(100), nullable=False)
    regex_pattern = Column(String(255))
    weight = Column(Float, default=1.0)
    is_enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    word_package = relationship("WordPackage", back_populates="sensitive_words")


class AlertRule(Base):
    __tablename__ = "alert_rules"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    name = Column(String(100), nullable=False)
    source_type = Column(String(50))
    min_score = Column(Float, default=0.0)
    notification_level = Column(String(20))
    channels = Column(JSON, nullable=False)
    is_enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    customer = relationship("Customer", back_populates="alert_rules")


class MonitoredData(Base):
    __tablename__ = "monitored_data"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    source_type = Column(String(50), nullable=False)
    source_weight = Column(Float, default=1.0)
    title = Column(String(255))
    content = Column(Text, nullable=False)
    url = Column(String(500))
    author = Column(String(100))
    publish_time = Column(DateTime)
    raw_data = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow)

    alerts = relationship("Alert", back_populates="monitored_data")


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    monitored_data_id = Column(Integer, ForeignKey("monitored_data.id"), nullable=False)
    alert_no = Column(String(32), unique=True, nullable=False)
    hit_words = Column(JSON, nullable=False)
    score = Column(Float, nullable=False)
    notification_level = Column(String(20), nullable=False)
    channels = Column(JSON, nullable=False)
    status = Column(String(20), default="pending")
    is_acknowledged = Column(Boolean, default=False)
    acknowledged_at = Column(DateTime)
    acknowledged_by = Column(String(100))
    is_false_positive = Column(Boolean, default=False)
    false_positive_reason = Column(String(255))
    delivery_status = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    customer = relationship("Customer", back_populates="alerts")
    monitored_data = relationship("MonitoredData", back_populates="alerts")


class AlertTask(Base):
    __tablename__ = "alert_tasks"

    id = Column(Integer, primary_key=True, index=True)
    alert_id = Column(Integer, ForeignKey("alerts.id"), nullable=False)
    channel = Column(String(20), nullable=False)
    status = Column(String(20), default="pending")
    retry_count = Column(Integer, default=0)
    last_attempt_at = Column(DateTime)
    error_message = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
