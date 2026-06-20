from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class NotificationLevel(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class PackageType(str, Enum):
    EXCLUSIVE = "exclusive"
    INDUSTRY = "industry"
    TEMPORARY = "temporary"


class ChannelType(str, Enum):
    SMS = "sms"
    WECHAT = "wechat"
    DINGTALK = "dingtalk"
    CALLBACK = "callback"


class AlertStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    DELIVERED = "delivered"
    FAILED = "failed"
    PARTIAL = "partial"


class DeliveryLogStatus(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"
    RETRYING = "retrying"


class CustomerBase(BaseModel):
    name: str = Field(..., max_length=100)
    callback_url: Optional[str] = Field(None, max_length=255)
    sms_mobiles: Optional[List[str]] = None
    wechat_webhook: Optional[str] = Field(None, max_length=255)
    dingtalk_webhook: Optional[str] = Field(None, max_length=255)


class CustomerCreate(CustomerBase):
    pass


class CustomerUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    callback_url: Optional[str] = Field(None, max_length=255)
    sms_mobiles: Optional[List[str]] = None
    wechat_webhook: Optional[str] = Field(None, max_length=255)
    dingtalk_webhook: Optional[str] = Field(None, max_length=255)
    is_active: Optional[bool] = None


class CustomerResponse(CustomerBase):
    id: int
    api_key: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class SensitiveWordBase(BaseModel):
    word: str = Field(..., max_length=100)
    regex_pattern: Optional[str] = Field(None, max_length=255)
    weight: float = Field(1.0, ge=0.1, le=10.0)
    is_enabled: bool = True


class SensitiveWordCreate(SensitiveWordBase):
    pass


class SensitiveWordUpdate(BaseModel):
    word: Optional[str] = Field(None, max_length=100)
    regex_pattern: Optional[str] = Field(None, max_length=255)
    weight: Optional[float] = Field(None, ge=0.1, le=10.0)
    is_enabled: Optional[bool] = None


class SensitiveWordResponse(SensitiveWordBase):
    id: int
    word_package_id: int
    created_at: datetime

    model_config = {"from_attributes": True}


class WordPackageBase(BaseModel):
    name: str = Field(..., max_length=100)
    package_type: PackageType
    notification_level: NotificationLevel = NotificationLevel.NORMAL
    weight_multiplier: float = Field(1.0, ge=0.1, le=10.0)
    is_enabled: bool = True
    description: Optional[str] = Field(None, max_length=255)
    expires_at: Optional[datetime] = None


class WordPackageCreate(WordPackageBase):
    sensitive_words: Optional[List[SensitiveWordCreate]] = None


class WordPackageUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    notification_level: Optional[NotificationLevel] = None
    weight_multiplier: Optional[float] = Field(None, ge=0.1, le=10.0)
    is_enabled: Optional[bool] = None
    description: Optional[str] = Field(None, max_length=255)
    expires_at: Optional[datetime] = None


class WordPackageResponse(WordPackageBase):
    id: int
    customer_id: int
    created_at: datetime
    sensitive_words: List[SensitiveWordResponse] = []

    model_config = {"from_attributes": True}


class AlertRuleBase(BaseModel):
    name: str = Field(..., max_length=100)
    priority: int = Field(0, ge=0, le=100)
    source_type: Optional[str] = Field(None, max_length=50)
    min_score: float = Field(0.0, ge=0.0)
    notification_level: Optional[NotificationLevel] = None
    channels: List[ChannelType]
    is_enabled: bool = True

    quiet_hours_enabled: bool = False
    quiet_hours_start: str = Field("22:00", max_length=5)
    quiet_hours_end: str = Field("08:00", max_length=5)
    quiet_hours_level_bypass: NotificationLevel = NotificationLevel.URGENT

    escalation_enabled: bool = False
    escalation_after_failures: int = Field(2, ge=1, le=10)
    escalation_add_channels: List[ChannelType] = []


class AlertRuleCreate(AlertRuleBase):
    pass


class AlertRuleUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    priority: Optional[int] = Field(None, ge=0, le=100)
    source_type: Optional[str] = Field(None, max_length=50)
    min_score: Optional[float] = Field(None, ge=0.0)
    notification_level: Optional[NotificationLevel] = None
    channels: Optional[List[ChannelType]] = None
    is_enabled: Optional[bool] = None

    quiet_hours_enabled: Optional[bool] = None
    quiet_hours_start: Optional[str] = Field(None, max_length=5)
    quiet_hours_end: Optional[str] = Field(None, max_length=5)
    quiet_hours_level_bypass: Optional[NotificationLevel] = None

    escalation_enabled: Optional[bool] = None
    escalation_after_failures: Optional[int] = Field(None, ge=1, le=10)
    escalation_add_channels: Optional[List[ChannelType]] = None


class AlertRuleResponse(AlertRuleBase):
    id: int
    customer_id: int
    created_at: datetime

    model_config = {"from_attributes": True}


class MonitoredDataSubmit(BaseModel):
    source_type: str = Field(..., max_length=50)
    source_weight: float = Field(1.0, ge=0.1, le=10.0)
    title: Optional[str] = Field(None, max_length=255)
    content: str
    url: Optional[str] = Field(None, max_length=500)
    author: Optional[str] = Field(None, max_length=100)
    publish_time: Optional[datetime] = None
    raw_data: Optional[Dict[str, Any]] = None


class HitWordInfo(BaseModel):
    word: str
    word_package_id: int
    word_package_name: str
    package_type: str
    weight: float
    positions: List[int]


class AlertGenerateResponse(BaseModel):
    alert_no: str
    score: float
    notification_level: str
    hit_words: List[HitWordInfo]
    channels: List[str]
    status: str
    created_at: datetime


class MonitoredDataResponse(BaseModel):
    id: int
    customer_id: int
    source_type: str
    source_weight: float
    title: Optional[str]
    content: str
    url: Optional[str]
    author: Optional[str]
    publish_time: Optional[datetime]
    created_at: datetime
    alert: Optional[AlertGenerateResponse] = None

    model_config = {"from_attributes": True}


class DeliveryTaskDetail(BaseModel):
    channel: str
    status: str
    retry_count: int
    max_retries: int
    last_attempt_at: Optional[datetime] = None
    next_retry_at: Optional[datetime] = None
    error_message: Optional[str] = None
    is_escalation: bool = False
    escalation_trigger: Optional[str] = None
    delivered_at: Optional[datetime] = None


class DeliveryLogResponse(BaseModel):
    id: int
    channel: str
    attempt_number: int
    status: str
    attempted_at: datetime
    duration_ms: Optional[int] = None
    response_status: Optional[int] = None
    response_body: Optional[str] = None
    error_message: Optional[str] = None

    model_config = {"from_attributes": True}


class DeliveryStatusResponse(BaseModel):
    alert_no: str
    overall_status: str
    channels: Dict[str, DeliveryTaskDetail]
    logs: List[DeliveryLogResponse] = []


class AlertResponse(BaseModel):
    id: int
    customer_id: int
    alert_no: str
    hit_words: List[HitWordInfo]
    score: float
    notification_level: str
    channels: List[str]
    applied_rule_id: Optional[int] = None
    status: str
    is_acknowledged: bool
    acknowledged_at: Optional[datetime]
    acknowledged_by: Optional[str]
    is_false_positive: bool
    false_positive_reason: Optional[str]
    delivery_status: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AlertDetailResponse(AlertResponse):
    delivery_tasks: List[DeliveryTaskDetail] = []
    delivery_logs: List[DeliveryLogResponse] = []


class AlertAcknowledgeRequest(BaseModel):
    operator: str = Field(..., max_length=100)


class AlertFalsePositiveRequest(BaseModel):
    reason: str = Field(..., max_length=255)


class AlertQueryParams(BaseModel):
    status: Optional[str] = None
    notification_level: Optional[str] = None
    is_acknowledged: Optional[bool] = None
    is_false_positive: Optional[bool] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)


class ChannelTestRequest(BaseModel):
    channel: ChannelType
    phone: Optional[str] = Field(None, max_length=20)
    webhook_url: Optional[str] = Field(None, max_length=500)
    callback_url: Optional[str] = Field(None, max_length=500)


class ChannelTestResponse(BaseModel):
    success: bool
    channel: str
    duration_ms: int
    message: str
    request_info: Optional[Dict[str, Any]] = None
    response_status: Optional[int] = None
    response_body: Optional[str] = None
    error: Optional[str] = None


class AlertStatisticsResponse(BaseModel):
    total: int = 0
    pending: int = 0
    delivered: int = 0
    failed: int = 0
    processing: int = 0
    partial: int = 0
    acknowledged: int = 0
    false_positive: int = 0
    by_level: Dict[str, int] = {}
