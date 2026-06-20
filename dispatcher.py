import httpx
import json
import time
from typing import Dict, Any, Tuple, List
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
from config import settings
from models import Alert, AlertTask, Customer, MonitoredData, DeliveryLog, AlertRule
from schemas import AlertStatus, ChannelType


class AlertDispatcher:
    def __init__(self, db: Session):
        self.db = db
        self.base_retry_delay_seconds = 30
        self.retry_multiplier = 2

    async def dispatch_all(self):
        now = datetime.utcnow()
        pending_tasks = self.db.query(AlertTask).filter(
            AlertTask.status.in_([AlertStatus.PENDING, AlertStatus.FAILED]),
            AlertTask.retry_count < AlertTask.max_retries
        ).all()

        due_tasks = [
            t for t in pending_tasks
            if t.next_retry_at is None or t.next_retry_at <= now
        ]

        for task in due_tasks:
            await self.dispatch_single(task)

        await self._check_escalations()

    async def _check_escalations(self):
        rules = self.db.query(AlertRule).filter(
            AlertRule.escalation_enabled == True
        ).all()

        rule_map = {r.id: r for r in rules}

        alerts = self.db.query(Alert).filter(
            Alert.applied_rule_id.isnot(None),
            Alert.status.in_([AlertStatus.PROCESSING, AlertStatus.PARTIAL, AlertStatus.FAILED])
        ).all()

        for alert in alerts:
            rule = rule_map.get(alert.applied_rule_id)
            if not rule or not rule.escalation_enabled:
                continue

            escalation_channels = rule.escalation_add_channels or []
            if not escalation_channels:
                continue

            failed_tasks = self.db.query(AlertTask).filter(
                AlertTask.alert_id == alert.id,
                AlertTask.is_escalation == False,
                AlertTask.status == AlertStatus.FAILED,
                AlertTask.retry_count >= rule.escalation_after_failures
            ).all()

            if not failed_tasks:
                continue

            customer = self.db.query(Customer).filter(Customer.id == alert.customer_id).first()
            if not customer:
                continue

            existing_channels = {t.channel for t in alert.tasks}
            for ch_name in escalation_channels:
                if ch_name in existing_channels:
                    continue

                if ch_name == ChannelType.SMS.value and not customer.sms_mobiles:
                    continue
                if ch_name == ChannelType.WECHAT.value and not customer.wechat_webhook:
                    continue
                if ch_name == ChannelType.DINGTALK.value and not customer.dingtalk_webhook:
                    continue
                if ch_name == ChannelType.CALLBACK.value and not customer.callback_url:
                    continue

                escalation_task = AlertTask(
                    alert_id=alert.id,
                    channel=ch_name,
                    status=AlertStatus.PENDING,
                    max_retries=2,
                    is_escalation=True,
                    escalation_trigger=f"failures_reached_{rule.escalation_after_failures}"
                )
                self.db.add(escalation_task)

                alert.delivery_status[ch_name] = {
                    "status": "pending",
                    "retry_count": 0,
                    "max_retries": 2,
                    "is_escalation": True,
                    "escalation_trigger": escalation_task.escalation_trigger
                }

            self.db.commit()

    async def dispatch_single(self, task: AlertTask) -> Tuple[bool, str]:
        alert = self.db.query(Alert).filter(Alert.id == task.alert_id).first()
        if not alert:
            return False, "告警不存在"

        customer = self.db.query(Customer).filter(Customer.id == alert.customer_id).first()
        if not customer:
            return False, "客户不存在"

        monitored_data = self.db.query(MonitoredData).filter(
            MonitoredData.id == alert.monitored_data_id
        ).first()

        task.status = AlertStatus.PROCESSING
        task.last_attempt_at = datetime.utcnow()
        task.retry_count += 1

        attempt_number = task.retry_count
        start_time = time.time()

        delivery_log = DeliveryLog(
            alert_id=alert.id,
            task_id=task.id,
            channel=task.channel,
            attempt_number=attempt_number,
            status="retrying",
            attempted_at=task.last_attempt_at,
            request_info={}
        )
        self.db.add(delivery_log)
        self.db.flush()

        success, message, response_info = False, "", {}
        try:
            if task.channel == ChannelType.SMS.value:
                success, message, response_info = await self._send_sms(customer, alert, monitored_data)
            elif task.channel == ChannelType.WECHAT.value:
                success, message, response_info = await self._send_wechat(customer, alert, monitored_data)
            elif task.channel == ChannelType.DINGTALK.value:
                success, message, response_info = await self._send_dingtalk(customer, alert, monitored_data)
            elif task.channel == ChannelType.CALLBACK.value:
                success, message, response_info = await self._send_callback(customer, alert, monitored_data)
            else:
                message = f"不支持的渠道: {task.channel}"
                response_info = {}

            duration_ms = int((time.time() - start_time) * 1000)

            if success:
                task.status = AlertStatus.DELIVERED
                task.error_message = None
                task.next_retry_at = None
                delivery_log.status = "success"
                delivery_log.duration_ms = duration_ms
                delivery_log.response_status = response_info.get("status_code")
                delivery_log.response_body = response_info.get("response_body")
                delivery_log.raw_result = {"success": True, "message": message}

                alert.delivery_status[task.channel] = {
                    "status": "delivered",
                    "retry_count": task.retry_count,
                    "max_retries": task.max_retries,
                    "delivered_at": task.last_attempt_at.isoformat(),
                    "last_attempt_at": task.last_attempt_at.isoformat(),
                    "duration_ms": duration_ms,
                    "is_escalation": task.is_escalation,
                    "escalation_trigger": task.escalation_trigger
                }
                flag_modified(alert, "delivery_status")
            else:
                task.status = AlertStatus.FAILED
                task.error_message = message
                delivery_log.status = "failed"
                delivery_log.duration_ms = duration_ms
                delivery_log.error_message = message
                delivery_log.response_status = response_info.get("status_code")
                delivery_log.response_body = response_info.get("response_body")
                delivery_log.raw_result = {"success": False, "message": message}

                if task.retry_count < task.max_retries:
                    next_delay = self._calculate_retry_delay(task.retry_count)
                    task.next_retry_at = datetime.utcnow() + timedelta(seconds=next_delay)

                alert.delivery_status[task.channel] = {
                    "status": "failed",
                    "retry_count": task.retry_count,
                    "max_retries": task.max_retries,
                    "last_attempt_at": task.last_attempt_at.isoformat(),
                    "next_retry_at": task.next_retry_at.isoformat() if task.next_retry_at else None,
                    "error": message,
                    "is_escalation": task.is_escalation,
                    "escalation_trigger": task.escalation_trigger
                }
                flag_modified(alert, "delivery_status")

        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            task.status = AlertStatus.FAILED
            task.error_message = str(e)
            delivery_log.status = "failed"
            delivery_log.duration_ms = duration_ms
            delivery_log.error_message = str(e)
            delivery_log.raw_result = {"success": False, "error": str(e)}

            if task.retry_count < task.max_retries:
                next_delay = self._calculate_retry_delay(task.retry_count)
                task.next_retry_at = datetime.utcnow() + timedelta(seconds=next_delay)

            alert.delivery_status[task.channel] = {
                "status": "failed",
                "retry_count": task.retry_count,
                "max_retries": task.max_retries,
                "last_attempt_at": task.last_attempt_at.isoformat(),
                "next_retry_at": task.next_retry_at.isoformat() if task.next_retry_at else None,
                "error": str(e),
                "is_escalation": task.is_escalation,
                "escalation_trigger": task.escalation_trigger
            }
            flag_modified(alert, "delivery_status")
            message = str(e)

        self.db.flush()

        all_tasks = self.db.query(AlertTask).filter(AlertTask.alert_id == alert.id).all()
        delivered_count = sum(1 for t in all_tasks if t.status == AlertStatus.DELIVERED.value)
        failed_count = sum(1 for t in all_tasks if t.status == AlertStatus.FAILED.value)
        total = len(all_tasks)

        if delivered_count == total:
            alert.status = AlertStatus.DELIVERED
        elif failed_count == total:
            alert.status = AlertStatus.FAILED
        elif delivered_count > 0 and failed_count > 0:
            alert.status = "partial"
        else:
            alert.status = AlertStatus.PROCESSING

        self.db.commit()
        return success, message

    def _calculate_retry_delay(self, retry_count: int) -> int:
        return self.base_retry_delay_seconds * (self.retry_multiplier ** (retry_count - 1))

    def _build_alert_content(self, alert: Alert, monitored_data: MonitoredData) -> Dict[str, Any]:
        hit_words = [h["word"] for h in alert.hit_words]
        content = monitored_data.content[:200] + "..." if len(monitored_data.content) > 200 else monitored_data.content

        return {
            "alert_no": alert.alert_no,
            "level": alert.notification_level,
            "score": alert.score,
            "hit_words": hit_words,
            "source_type": monitored_data.source_type,
            "title": monitored_data.title,
            "content": content,
            "url": monitored_data.url,
            "author": monitored_data.author,
            "publish_time": monitored_data.publish_time.isoformat() if monitored_data.publish_time else None,
            "created_at": alert.created_at.isoformat()
        }

    async def _send_sms(self, customer: Customer, alert: Alert, monitored_data: MonitoredData) -> Tuple[bool, str, Dict[str, Any]]:
        if not customer.sms_mobiles:
            return False, "未配置短信手机号", {}

        hit_words = [h["word"] for h in alert.hit_words]
        content = f"【舆情告警】{alert.notification_level.upper()} 命中: {','.join(hit_words[:5])} 分数:{alert.score}"

        request_info = {"mobiles": customer.sms_mobiles, "content": content}

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    settings.SMS_API_URL,
                    headers={"Authorization": f"Bearer {settings.SMS_API_KEY}"},
                    json=request_info
                )
                response_body = response.text
                if response.status_code == 200:
                    return True, "短信发送成功", {"status_code": response.status_code, "response_body": response_body}
                else:
                    return False, f"短信发送失败: {response.status_code} - {response.text}", {"status_code": response.status_code, "response_body": response_body}
        except Exception as e:
            return False, f"短信发送异常: {str(e)}", {"status_code": None, "response_body": None}

    async def _send_wechat(self, customer: Customer, alert: Alert, monitored_data: MonitoredData) -> Tuple[bool, str, Dict[str, Any]]:
        if not customer.wechat_webhook:
            return False, "未配置企业微信Webhook", {}

        data = self._build_alert_content(alert, monitored_data)
        hit_words_str = "、".join(data["hit_words"])

        markdown = f"""
## <font color="warning">舆情告警 - {alert.notification_level.upper()}</font>

**告警编号**: {data['alert_no']}
**告警分数**: {data['score']}
**命中词**: {hit_words_str}
**来源类型**: {data['source_type']}

**标题**: {data['title'] or '无'}
**内容摘要**: {data['content']}

**发布时间**: {data['publish_time'] or '未知'}
**原文链接**: [点击查看]({data['url']})

**告警时间**: {data['created_at']}
"""

        payload = {
            "msgtype": "markdown",
            "markdown": {"content": markdown.strip()}
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    customer.wechat_webhook,
                    json=payload
                )
                response_body = response.text
                try:
                    result = response.json()
                except Exception:
                    result = {}

                if result.get("errcode") == 0:
                    return True, "企业微信发送成功", {"status_code": response.status_code, "response_body": response_body}
                else:
                    return False, f"企业微信发送失败: {result.get('errmsg', response.text)}", {"status_code": response.status_code, "response_body": response_body}
        except Exception as e:
            return False, f"企业微信发送异常: {str(e)}", {"status_code": None, "response_body": None}

    async def _send_dingtalk(self, customer: Customer, alert: Alert, monitored_data: MonitoredData) -> Tuple[bool, str, Dict[str, Any]]:
        if not customer.dingtalk_webhook:
            return False, "未配置钉钉Webhook", {}

        data = self._build_alert_content(alert, monitored_data)
        hit_words_str = "、".join(data["hit_words"])

        level_colors = {
            "low": "#1aaf6c",
            "normal": "#4285f4",
            "high": "#ff9800",
            "urgent": "#f44336"
        }
        color = level_colors.get(alert.notification_level, "#4285f4")

        markdown = f"""
# ![screenshot]({color}) 舆情告警 - {alert.notification_level.upper()}

**告警编号**: {data['alert_no']}
**告警分数**: {data['score']}
**命中词**: {hit_words_str}
**来源类型**: {data['source_type']}

**标题**: {data['title'] or '无'}
**内容摘要**: {data['content']}

**发布时间**: {data['publish_time'] or '未知'}
**原文链接**: [点击查看]({data['url']})

**告警时间**: {data['created_at']}
"""

        payload = {
            "msgtype": "markdown",
            "markdown": {
                "title": f"舆情告警-{alert.notification_level.upper()}",
                "text": markdown.strip()
            }
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    customer.dingtalk_webhook,
                    json=payload
                )
                response_body = response.text
                try:
                    result = response.json()
                except Exception:
                    result = {}

                if result.get("errcode") == 0:
                    return True, "钉钉发送成功", {"status_code": response.status_code, "response_body": response_body}
                else:
                    return False, f"钉钉发送失败: {result.get('errmsg', response.text)}", {"status_code": response.status_code, "response_body": response_body}
        except Exception as e:
            return False, f"钉钉发送异常: {str(e)}", {"status_code": None, "response_body": None}

    async def _send_callback(self, customer: Customer, alert: Alert, monitored_data: MonitoredData) -> Tuple[bool, str, Dict[str, Any]]:
        if not customer.callback_url:
            return False, "未配置回调地址", {}

        data = self._build_alert_content(alert, monitored_data)
        data.update({
            "id": alert.id,
            "status": alert.status,
            "is_acknowledged": alert.is_acknowledged,
            "is_false_positive": alert.is_false_positive,
            "hit_words_detail": alert.hit_words
        })

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    customer.callback_url,
                    headers={
                        "Content-Type": "application/json",
                        "X-Alert-Signature": customer.api_key[:16]
                    },
                    json=data
                )
                response_body = response.text
                if 200 <= response.status_code < 300:
                    return True, "回调推送成功", {"status_code": response.status_code, "response_body": response_body}
                else:
                    return False, f"回调推送失败: {response.status_code} - {response.text}", {"status_code": response.status_code, "response_body": response_body}
        except Exception as e:
            return False, f"回调推送异常: {str(e)}", {"status_code": None, "response_body": None}
