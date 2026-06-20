from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List
from database import get_db
from models import Customer, AlertRule
from schemas import AlertRuleCreate, AlertRuleUpdate, AlertRuleResponse
from dependencies import get_current_customer

router = APIRouter(prefix="/alert-rules", tags=["告警规则"])


@router.post("", response_model=AlertRuleResponse, status_code=status.HTTP_201_CREATED)
def create_alert_rule(
    rule_in: AlertRuleCreate,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    existing = db.query(AlertRule).filter(
        AlertRule.customer_id == current_customer.id,
        AlertRule.name == rule_in.name
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"规则名称 {rule_in.name} 已存在"
        )
    
    rule = AlertRule(
        customer_id=current_customer.id,
        **rule_in.model_dump()
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@router.get("", response_model=List[AlertRuleResponse])
def list_alert_rules(
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    rules = db.query(AlertRule).filter(
        AlertRule.customer_id == current_customer.id
    ).order_by(AlertRule.created_at.desc()).all()
    return rules


@router.get("/{rule_id}", response_model=AlertRuleResponse)
def get_alert_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    rule = db.query(AlertRule).filter(
        AlertRule.id == rule_id,
        AlertRule.customer_id == current_customer.id
    ).first()
    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="告警规则不存在"
        )
    return rule


@router.put("/{rule_id}", response_model=AlertRuleResponse)
def update_alert_rule(
    rule_id: int,
    rule_in: AlertRuleUpdate,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    rule = db.query(AlertRule).filter(
        AlertRule.id == rule_id,
        AlertRule.customer_id == current_customer.id
    ).first()
    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="告警规则不存在"
        )
    
    update_data = rule_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(rule, field, value)
    
    db.commit()
    db.refresh(rule)
    return rule


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_alert_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    rule = db.query(AlertRule).filter(
        AlertRule.id == rule_id,
        AlertRule.customer_id == current_customer.id
    ).first()
    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="告警规则不存在"
        )
    db.delete(rule)
    db.commit()
    return None
