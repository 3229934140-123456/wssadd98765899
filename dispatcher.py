import httpx
import json
from typing import Dict, Any, Tuple
from datetime import datetime
from sqlalchemy.orm import Session
from config import settings
from models import Alert, AlertTask, Customer, MonitoredData
from schemas import AlertStatus, ChannelType


class AlertDispatcher:
    def __init__(self, db: Session):
        self.db = db
        self.max_retries = settings.MAX_RETRY_TIMES

    async def dispatch_all(self):
        pending_tasks = self.db.query(AlertTask).filter(
            AlertTask.status.in_([AlertStatus.PENDING, AlertStatus.FAILED]),
            AlertTask.retry_count < self.max_retries
        ).all()

        for task in pending_tasks:
            await self.dispatch_single(task)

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
        self.db.commit()

        alert.delivery_status[task.channel] = {
            "status": "processing",
            "retry_count": task.retry_count
        }
        self.db.commit()

        success, message = False, ""
        try:
            if task.channel == ChannelType.SMS:
                success, message = await self._send_sms(customer, alert, monitored_data)
            elif task.channel == ChannelType.WECHAT:
                success, message = await self._send_wechat(customer, alert, monitored_data)
            elif task.channel == ChannelType.DINGTALK:
                success, message = await self._send_dingtalk(customer, alert, monitored_data)
            elif task.channel == ChannelType.CALLBACK:
                success, message = await self._send_callback(customer, alert, monitored_data)
            else:
                message = f"不支持的渠道: {task.channel}"

            if success:
                task.status = AlertStatus.DELIVERED
                alert.delivery_status[task.channel] = {
                    "status": "delivered",
                    "retry_count": task.retry_count,
                    "delivered_at": task.last_attempt_at.isoformat()
                }
            else:
                task.status = AlertStatus.FAILED
                task.error_message = message
                alert.delivery_status[task.channel] = {
                    "status": "failed",
                    "retry_count": task.retry_count,
                    "error": message
                }

        except Exception as e:
            task.status = AlertStatus.FAILED
            task.error_message = str(e)
            alert.delivery_status[task.channel] = {
                "status": "failed",
                "retry_count": task.retry_count,
                "error": str(e)
            }
            message = str(e)

        all_delivered = all(
            v.get("status") == "delivered"
            for v in alert.delivery_status.values()
        )
        all_failed = all(
            v.get("status") == "failed"
            for v in alert.delivery_status.values()
        )

        if all_delivered:
            alert.status = AlertStatus.DELIVERED
        elif all_failed:
            alert.status = AlertStatus.FAILED
        else:
            alert.status = AlertStatus.PROCESSING

        self.db.commit()
        return success, message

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

    async def _send_sms(self, customer: Customer, alert: Alert, monitored_data: MonitoredData) -> Tuple[bool, str]:
        if not customer.sms_mobiles:
            return False, "未配置短信手机号"

        hit_words = [h["word"] for h in alert.hit_words]
        content = f"【舆情告警】{alert.notification_level.upper()} 命中: {','.join(hit_words[:5])} 分数:{alert.score}"

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    settings.SMS_API_URL,
                    headers={"Authorization": f"Bearer {settings.SMS_API_KEY}"},
                    json={
                        "mobiles": customer.sms_mobiles,
                        "content": content
                    }
                )
                if response.status_code == 200:
                    return True, "短信发送成功"
                else:
                    return False, f"短信发送失败: {response.status_code} - {response.text}"
        except Exception as e:
            return False, f"短信发送异常: {str(e)}"

    async def _send_wechat(self, customer: Customer, alert: Alert, monitored_data: MonitoredData) -> Tuple[bool, str]:
        if not customer.wechat_webhook:
            return False, "未配置企业微信Webhook"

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

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    customer.wechat_webhook,
                    json={
                        "msgtype": "markdown",
                        "markdown": {"content": markdown.strip()}
                    }
                )
                result = response.json()
                if result.get("errcode") == 0:
                    return True, "企业微信发送成功"
                else:
                    return False, f"企业微信发送失败: {result.get('errmsg', response.text)}"
        except Exception as e:
            return False, f"企业微信发送异常: {str(e)}"

    async def _send_dingtalk(self, customer: Customer, alert: Alert, monitored_data: MonitoredData) -> Tuple[bool, str]:
        if not customer.dingtalk_webhook:
            return False, "未配置钉钉Webhook"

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

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    customer.dingtalk_webhook,
                    json={
                        "msgtype": "markdown",
                        "markdown": {
                            "title": f"舆情告警-{alert.notification_level.upper()}",
                            "text": markdown.strip()
                        }
                    }
                )
                result = response.json()
                if result.get("errcode") == 0:
                    return True, "钉钉发送成功"
                else:
                    return False, f"钉钉发送失败: {result.get('errmsg', response.text)}"
        except Exception as e:
            return False, f"钉钉发送异常: {str(e)}"

    async def _send_callback(self, customer: Customer, alert: Alert, monitored_data: MonitoredData) -> Tuple[bool, str]:
        if not customer.callback_url:
            return False, "未配置回调地址"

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
                if 200 <= response.status_code < 300:
                    return True, "回调推送成功"
                else:
                    return False, f"回调推送失败: {response.status_code} - {response.text}"
        except Exception as e:
            return False, f"回调推送异常: {str(e)}"
