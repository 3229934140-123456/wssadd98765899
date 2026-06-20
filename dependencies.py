from fastapi import Depends, HTTPException, status, Header
from sqlalchemy.orm import Session
from database import get_db
from models import Customer
import secrets
import uuid


def generate_api_key() -> str:
    return secrets.token_hex(32)


def generate_alert_no() -> str:
    return f"ALT{uuid.uuid4().hex[:12].upper()}"


def get_current_customer(
    x_api_key: str = Header(..., description="客户API密钥"),
    db: Session = Depends(get_db)
) -> Customer:
    customer = db.query(Customer).filter(
        Customer.api_key == x_api_key,
        Customer.is_active == True
    ).first()
    if not customer:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的API密钥或客户已被禁用"
        )
    return customer


def level_to_score(level: str) -> int:
    level_map = {
        "low": 1,
        "normal": 2,
        "high": 3,
        "urgent": 4
    }
    return level_map.get(level, 2)
