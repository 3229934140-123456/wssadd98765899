from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from sqlalchemy.orm import Session
from typing import Optional
from database import get_db
from models import Customer, MonitoredData
from schemas import (
    MonitoredDataSubmit, MonitoredDataResponse,
    AlertGenerateResponse, HitWordInfo
)
from dependencies import get_current_customer
from alert_engine import AlertEngine

router = APIRouter(prefix="/monitor", tags=["监测数据"])


@router.post("/data", response_model=MonitoredDataResponse, status_code=status.HTTP_201_CREATED)
def submit_monitored_data(
    data_in: MonitoredDataSubmit,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    monitored_data = MonitoredData(
        customer_id=current_customer.id,
        **data_in.model_dump()
    )
    db.add(monitored_data)
    db.flush()

    engine = AlertEngine(db)
    alert = engine.process_monitored_data(current_customer, monitored_data)

    db.commit()
    db.refresh(monitored_data)

    alert_response = None
    if alert:
        hit_words_info = [
            HitWordInfo(
                word=h["word"],
                word_package_id=h["word_package_id"],
                word_package_name=h["word_package_name"],
                package_type=h["package_type"],
                weight=h["weight"],
                positions=h["positions"]
            )
            for h in alert.hit_words
        ]
        alert_response = AlertGenerateResponse(
            alert_no=alert.alert_no,
            score=alert.score,
            notification_level=alert.notification_level,
            hit_words=hit_words_info,
            channels=alert.channels,
            status=alert.status,
            created_at=alert.created_at
        )

    response = MonitoredDataResponse(
        id=monitored_data.id,
        customer_id=monitored_data.customer_id,
        source_type=monitored_data.source_type,
        source_weight=monitored_data.source_weight,
        title=monitored_data.title,
        content=monitored_data.content,
        url=monitored_data.url,
        author=monitored_data.author,
        publish_time=monitored_data.publish_time,
        created_at=monitored_data.created_at,
        alert=alert_response
    )

    return response


@router.post("/data/batch", status_code=status.HTTP_201_CREATED)
def submit_batch_data(
    data_list: list[MonitoredDataSubmit],
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    if len(data_list) > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="批量提交最多支持100条数据"
        )

    engine = AlertEngine(db)
    results = []

    for data_in in data_list:
        monitored_data = MonitoredData(
            customer_id=current_customer.id,
            **data_in.model_dump()
        )
        db.add(monitored_data)
        db.flush()

        alert = engine.process_monitored_data(current_customer, monitored_data)

        alert_info = None
        if alert:
            hit_words = [h["word"] for h in alert.hit_words]
            alert_info = {
                "alert_no": alert.alert_no,
                "score": alert.score,
                "notification_level": alert.notification_level,
                "hit_words": hit_words,
                "channels": alert.channels,
                "status": alert.status
            }

        results.append({
            "data_id": monitored_data.id,
            "alert_generated": alert is not None,
            "alert": alert_info
        })

    db.commit()

    return {
        "total": len(data_list),
        "alert_count": sum(1 for r in results if r["alert_generated"]),
        "results": results
    }


@router.get("/data/{data_id}", response_model=MonitoredDataResponse)
def get_monitored_data(
    data_id: int,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    monitored_data = db.query(MonitoredData).filter(
        MonitoredData.id == data_id,
        MonitoredData.customer_id == current_customer.id
    ).first()

    if not monitored_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="监测数据不存在"
        )

    alert_response = None
    if monitored_data.alerts:
        alert = monitored_data.alerts[0]
        hit_words_info = [
            HitWordInfo(
                word=h["word"],
                word_package_id=h["word_package_id"],
                word_package_name=h["word_package_name"],
                package_type=h["package_type"],
                weight=h["weight"],
                positions=h["positions"]
            )
            for h in alert.hit_words
        ]
        alert_response = AlertGenerateResponse(
            alert_no=alert.alert_no,
            score=alert.score,
            notification_level=alert.notification_level,
            hit_words=hit_words_info,
            channels=alert.channels,
            status=alert.status,
            created_at=alert.created_at
        )

    return MonitoredDataResponse(
        id=monitored_data.id,
        customer_id=monitored_data.customer_id,
        source_type=monitored_data.source_type,
        source_weight=monitored_data.source_weight,
        title=monitored_data.title,
        content=monitored_data.content,
        url=monitored_data.url,
        author=monitored_data.author,
        publish_time=monitored_data.publish_time,
        created_at=monitored_data.created_at,
        alert=alert_response
    )
