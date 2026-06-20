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
    source_type: Optional[str] = Field(None, max_length=50)
    min_score: float = Field(0.0, ge=0.0)
    notification_level: Optional[NotificationLevel] = None
    channels: List[ChannelType]
    is_enabled: bool = True


class AlertRuleCreate(AlertRuleBase):
    pass


class AlertRuleUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    source_type: Optional[str] = Field(None, max_length=50)
    min_score: Optional[float] = Field(None, ge=0.0)
    notification_level: Optional[NotificationLevel] = None
    channels: Optional[List[ChannelType]] = None
    is_enabled: Optional[bool] = None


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


class AlertResponse(BaseModel):
    id: int
    customer_id: int
    alert_no: str
    hit_words: List[HitWordInfo]
    score: float
    notification_level: str
    channels: List[str]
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
