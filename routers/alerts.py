from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import and_
from typing import List, Optional, Dict, Any
from datetime import datetime
from database import get_db
from models import Customer, Alert, AlertTask, DeliveryLog
from schemas import (
    AlertResponse, AlertDetailResponse, AlertAcknowledgeRequest, AlertFalsePositiveRequest,
    AlertStatus, NotificationLevel, DeliveryStatusResponse, DeliveryTaskDetail,
    DeliveryLogResponse, AlertStatisticsResponse
)
from dependencies import get_current_customer

router = APIRouter(prefix="/alerts", tags=["告警管理"])


def _build_hit_words(alert: Alert) -> List[Dict[str, Any]]:
    return [
        {
            "word": h["word"],
            "word_package_id": h["word_package_id"],
            "word_package_name": h["word_package_name"],
            "package_type": h["package_type"],
            "weight": h["weight"],
            "positions": h["positions"]
        }
        for h in alert.hit_words
    ]


def _build_delivery_tasks(alert: Alert) -> List[DeliveryTaskDetail]:
    tasks = []
    for task in alert.tasks:
        delivered_at = None
        if task.status == AlertStatus.DELIVERED.value:
            delivered_at = task.last_attempt_at

        tasks.append(DeliveryTaskDetail(
            channel=task.channel,
            status=task.status,
            retry_count=task.retry_count,
            max_retries=task.max_retries,
            last_attempt_at=task.last_attempt_at,
            next_retry_at=task.next_retry_at,
            error_message=task.error_message,
            is_escalation=task.is_escalation,
            escalation_trigger=task.escalation_trigger,
            delivered_at=delivered_at
        ))
    return tasks


def _build_delivery_logs(alert: Alert) -> List[DeliveryLogResponse]:
    logs = sorted(alert.delivery_logs, key=lambda x: (x.channel, x.attempt_number))
    return [DeliveryLogResponse.model_validate(log) for log in logs]


@router.get("", response_model=Dict[str, Any])
def list_alerts(
    status: Optional[AlertStatus] = Query(None, description="告警状态"),
    notification_level: Optional[NotificationLevel] = Query(None, description="通知等级"),
    is_acknowledged: Optional[bool] = Query(None, description="是否已确认"),
    is_false_positive: Optional[bool] = Query(None, description="是否为误报"),
    start_time: Optional[datetime] = Query(None, description="开始时间"),
    end_time: Optional[datetime] = Query(None, description="结束时间"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量"),
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    query = db.query(Alert).filter(Alert.customer_id == current_customer.id)

    if status:
        query = query.filter(Alert.status == status)
    if notification_level:
        query = query.filter(Alert.notification_level == notification_level)
    if is_acknowledged is not None:
        query = query.filter(Alert.is_acknowledged == is_acknowledged)
    if is_false_positive is not None:
        query = query.filter(Alert.is_false_positive == is_false_positive)
    if start_time:
        query = query.filter(Alert.created_at >= start_time)
    if end_time:
        query = query.filter(Alert.created_at <= end_time)

    total = query.count()
    alerts = query.order_by(Alert.created_at.desc()) \
        .offset((page - 1) * page_size) \
        .limit(page_size) \
        .all()

    items = []
    for alert in alerts:
        items.append({
            "id": alert.id,
            "customer_id": alert.customer_id,
            "alert_no": alert.alert_no,
            "hit_words": _build_hit_words(alert),
            "score": alert.score,
            "notification_level": alert.notification_level,
            "channels": alert.channels,
            "applied_rule_id": alert.applied_rule_id,
            "status": alert.status,
            "is_acknowledged": alert.is_acknowledged,
            "acknowledged_at": alert.acknowledged_at,
            "acknowledged_by": alert.acknowledged_by,
            "is_false_positive": alert.is_false_positive,
            "false_positive_reason": alert.false_positive_reason,
            "delivery_status": alert.delivery_status or {},
            "created_at": alert.created_at,
            "updated_at": alert.updated_at
        })

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items
    }


@router.get("/{alert_no}", response_model=AlertDetailResponse)
def get_alert(
    alert_no: str,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    alert = db.query(Alert).filter(
        Alert.alert_no == alert_no,
        Alert.customer_id == current_customer.id
    ).first()
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="告警不存在"
        )

    return AlertDetailResponse(
        id=alert.id,
        customer_id=alert.customer_id,
        alert_no=alert.alert_no,
        hit_words=_build_hit_words(alert),
        score=alert.score,
        notification_level=alert.notification_level,
        channels=alert.channels,
        applied_rule_id=alert.applied_rule_id,
        status=alert.status,
        is_acknowledged=alert.is_acknowledged,
        acknowledged_at=alert.acknowledged_at,
        acknowledged_by=alert.acknowledged_by,
        is_false_positive=alert.is_false_positive,
        false_positive_reason=alert.false_positive_reason,
        delivery_status=alert.delivery_status or {},
        created_at=alert.created_at,
        updated_at=alert.updated_at,
        delivery_tasks=_build_delivery_tasks(alert),
        delivery_logs=_build_delivery_logs(alert)
    )


@router.get("/{alert_no}/delivery-status", response_model=DeliveryStatusResponse)
def get_delivery_status(
    alert_no: str,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    alert = db.query(Alert).filter(
        Alert.alert_no == alert_no,
        Alert.customer_id == current_customer.id
    ).first()
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="告警不存在"
        )

    channels_dict = {}
    for task in alert.tasks:
        delivered_at = None
        if task.status == AlertStatus.DELIVERED.value:
            delivered_at = task.last_attempt_at

        channels_dict[task.channel] = DeliveryTaskDetail(
            channel=task.channel,
            status=task.status,
            retry_count=task.retry_count,
            max_retries=task.max_retries,
            last_attempt_at=task.last_attempt_at,
            next_retry_at=task.next_retry_at,
            error_message=task.error_message,
            is_escalation=task.is_escalation,
            escalation_trigger=task.escalation_trigger,
            delivered_at=delivered_at
        )

    logs = _build_delivery_logs(alert)

    return DeliveryStatusResponse(
        alert_no=alert_no,
        overall_status=alert.status,
        channels=channels_dict,
        logs=logs
    )


@router.get("/{alert_no}/delivery-logs", response_model=List[DeliveryLogResponse])
def list_delivery_logs(
    alert_no: str,
    channel: Optional[str] = Query(None, description="渠道筛选"),
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    alert = db.query(Alert).filter(
        Alert.alert_no == alert_no,
        Alert.customer_id == current_customer.id
    ).first()
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="告警不存在"
        )

    query = db.query(DeliveryLog).filter(DeliveryLog.alert_id == alert.id)
    if channel:
        query = query.filter(DeliveryLog.channel == channel)

    logs = query.order_by(DeliveryLog.attempted_at.desc()).all()
    return [DeliveryLogResponse.model_validate(log) for log in logs]


@router.post("/{alert_no}/acknowledge", response_model=AlertDetailResponse)
def acknowledge_alert(
    alert_no: str,
    req: AlertAcknowledgeRequest,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    alert = db.query(Alert).filter(
        Alert.alert_no == alert_no,
        Alert.customer_id == current_customer.id
    ).first()
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="告警不存在"
        )

    if alert.is_acknowledged:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该告警已被确认"
        )

    alert.is_acknowledged = True
    alert.acknowledged_at = datetime.utcnow()
    alert.acknowledged_by = req.operator
    db.commit()
    db.refresh(alert)

    return AlertDetailResponse(
        id=alert.id,
        customer_id=alert.customer_id,
        alert_no=alert.alert_no,
        hit_words=_build_hit_words(alert),
        score=alert.score,
        notification_level=alert.notification_level,
        channels=alert.channels,
        applied_rule_id=alert.applied_rule_id,
        status=alert.status,
        is_acknowledged=alert.is_acknowledged,
        acknowledged_at=alert.acknowledged_at,
        acknowledged_by=alert.acknowledged_by,
        is_false_positive=alert.is_false_positive,
        false_positive_reason=alert.false_positive_reason,
        delivery_status=alert.delivery_status or {},
        created_at=alert.created_at,
        updated_at=alert.updated_at,
        delivery_tasks=_build_delivery_tasks(alert),
        delivery_logs=_build_delivery_logs(alert)
    )


@router.post("/{alert_no}/false-positive", response_model=AlertDetailResponse)
def mark_false_positive(
    alert_no: str,
    req: AlertFalsePositiveRequest,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    alert = db.query(Alert).filter(
        Alert.alert_no == alert_no,
        Alert.customer_id == current_customer.id
    ).first()
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="告警不存在"
        )

    if alert.is_false_positive:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该告警已标记为误报"
        )

    alert.is_false_positive = True
    alert.false_positive_reason = req.reason
    db.commit()
    db.refresh(alert)

    return AlertDetailResponse(
        id=alert.id,
        customer_id=alert.customer_id,
        alert_no=alert.alert_no,
        hit_words=_build_hit_words(alert),
        score=alert.score,
        notification_level=alert.notification_level,
        channels=alert.channels,
        applied_rule_id=alert.applied_rule_id,
        status=alert.status,
        is_acknowledged=alert.is_acknowledged,
        acknowledged_at=alert.acknowledged_at,
        acknowledged_by=alert.acknowledged_by,
        is_false_positive=alert.is_false_positive,
        false_positive_reason=alert.false_positive_reason,
        delivery_status=alert.delivery_status or {},
        created_at=alert.created_at,
        updated_at=alert.updated_at,
        delivery_tasks=_build_delivery_tasks(alert),
        delivery_logs=_build_delivery_logs(alert)
    )


@router.get("/statistics/summary", response_model=AlertStatisticsResponse)
def get_alert_summary(
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    total = db.query(Alert).filter(Alert.customer_id == current_customer.id).count()
    pending = db.query(Alert).filter(
        Alert.customer_id == current_customer.id,
        Alert.status == AlertStatus.PENDING
    ).count()
    processing = db.query(Alert).filter(
        Alert.customer_id == current_customer.id,
        Alert.status == AlertStatus.PROCESSING
    ).count()
    delivered = db.query(Alert).filter(
        Alert.customer_id == current_customer.id,
        Alert.status == AlertStatus.DELIVERED
    ).count()
    failed = db.query(Alert).filter(
        Alert.customer_id == current_customer.id,
        Alert.status == AlertStatus.FAILED
    ).count()
    partial = db.query(Alert).filter(
        Alert.customer_id == current_customer.id,
        Alert.status == "partial"
    ).count()
    acknowledged = db.query(Alert).filter(
        Alert.customer_id == current_customer.id,
        Alert.is_acknowledged == True
    ).count()
    false_positive = db.query(Alert).filter(
        Alert.customer_id == current_customer.id,
        Alert.is_false_positive == True
    ).count()

    by_level = {}
    for level in NotificationLevel:
        count = db.query(Alert).filter(
            Alert.customer_id == current_customer.id,
            Alert.notification_level == level
        ).count()
        by_level[level.value] = count

    return AlertStatisticsResponse(
        total=total,
        pending=pending,
        delivered=delivered,
        failed=failed,
        processing=processing,
        partial=partial,
        acknowledged=acknowledged,
        false_positive=false_positive,
        by_level=by_level
    )
