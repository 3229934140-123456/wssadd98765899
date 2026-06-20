from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
import time
import httpx
from typing import Dict, Any
from database import get_db
from models import Customer
from schemas import ChannelTestRequest, ChannelTestResponse, ChannelType
from dependencies import get_current_customer
from config import settings

router = APIRouter(prefix="/channels", tags=["渠道管理"])


@router.post("/test", response_model=ChannelTestResponse)
async def test_channel(
    req: ChannelTestRequest,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    start_time = time.time()

    try:
        if req.channel == ChannelType.SMS:
            return await _test_sms(req, current_customer, start_time)
        elif req.channel == ChannelType.WECHAT:
            return await _test_wechat(req, current_customer, start_time)
        elif req.channel == ChannelType.DINGTALK:
            return await _test_dingtalk(req, current_customer, start_time)
        elif req.channel == ChannelType.CALLBACK:
            return await _test_callback(req, current_customer, start_time)
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"不支持的渠道类型: {req.channel}"
            )
    except HTTPException:
        raise
    except Exception as e:
        duration_ms = int((time.time() - start_time) * 1000)
        return ChannelTestResponse(
            success=False,
            channel=req.channel.value,
            duration_ms=duration_ms,
            message=f"测试异常: {str(e)}",
            error=str(e)
        )


async def _test_sms(req: ChannelTestRequest, customer: Customer, start_time: float) -> ChannelTestResponse:
    phone = req.phone
    if not phone:
        if not customer.sms_mobiles or len(customer.sms_mobiles) == 0:
            return ChannelTestResponse(
                success=False,
                channel=req.channel.value,
                duration_ms=int((time.time() - start_time) * 1000),
                message="请提供测试手机号，或先在客户信息中配置短信手机号",
                error="缺少手机号参数"
            )
        phone = customer.sms_mobiles[0]

    content = "【舆情告警】这是一条连通性测试短信，您的告警服务短信渠道配置正常。"

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                settings.SMS_API_URL,
                headers={"Authorization": f"Bearer {settings.SMS_API_KEY}"},
                json={
                    "mobiles": [phone],
                    "content": content
                }
            )
            duration_ms = int((time.time() - start_time) * 1000)
            response_body = response.text

            if response.status_code == 200:
                return ChannelTestResponse(
                    success=True,
                    channel=req.channel.value,
                    duration_ms=duration_ms,
                    message="短信测试发送成功",
                    request_info={"phone": phone, "content": content},
                    response_status=response.status_code,
                    response_body=response_body
                )
            else:
                return ChannelTestResponse(
                    success=False,
                    channel=req.channel.value,
                    duration_ms=duration_ms,
                    message=f"短信发送失败: HTTP {response.status_code}",
                    request_info={"phone": phone, "content": content},
                    response_status=response.status_code,
                    response_body=response_body,
                    error=f"HTTP {response.status_code}"
                )
    except Exception as e:
        duration_ms = int((time.time() - start_time) * 1000)
        return ChannelTestResponse(
            success=False,
            channel=req.channel.value,
            duration_ms=duration_ms,
            message=f"短信连接异常: {str(e)}",
            request_info={"phone": phone, "content": content},
            error=str(e)
        )


async def _test_wechat(req: ChannelTestRequest, customer: Customer, start_time: float) -> ChannelTestResponse:
    webhook_url = req.webhook_url
    if not webhook_url:
        if not customer.wechat_webhook:
            return ChannelTestResponse(
                success=False,
                channel=req.channel.value,
                duration_ms=int((time.time() - start_time) * 1000),
                message="请提供企业微信Webhook地址，或先在客户信息中配置",
                error="缺少Webhook地址参数"
            )
        webhook_url = customer.wechat_webhook

    markdown = """
## <font color="info">舆情告警 - 连通性测试</font>

**测试说明**: 这是一条连通性测试消息
**测试时间**: {test_time}
**客户名称**: {customer_name}

如果您看到这条消息，说明企业微信告警渠道配置正常。

> 此消息由舆情告警服务自动发送
""".format(
        test_time=time.strftime("%Y-%m-%d %H:%M:%S"),
        customer_name=customer.name
    )

    payload = {
        "msgtype": "markdown",
        "markdown": {"content": markdown.strip()}
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                webhook_url,
                json=payload
            )
            duration_ms = int((time.time() - start_time) * 1000)
            response_body = response.text

            try:
                result = response.json()
            except Exception:
                result = {}

            if result.get("errcode") == 0:
                return ChannelTestResponse(
                    success=True,
                    channel=req.channel.value,
                    duration_ms=duration_ms,
                    message="企业微信测试发送成功",
                    request_info={"webhook_url": webhook_url, "msgtype": "markdown"},
                    response_status=response.status_code,
                    response_body=response_body
                )
            else:
                return ChannelTestResponse(
                    success=False,
                    channel=req.channel.value,
                    duration_ms=duration_ms,
                    message=f"企业微信发送失败: {result.get('errmsg', '未知错误')}",
                    request_info={"webhook_url": webhook_url, "msgtype": "markdown"},
                    response_status=response.status_code,
                    response_body=response_body,
                    error=result.get('errmsg', f"HTTP {response.status_code}")
                )
    except Exception as e:
        duration_ms = int((time.time() - start_time) * 1000)
        return ChannelTestResponse(
            success=False,
            channel=req.channel.value,
            duration_ms=duration_ms,
            message=f"企业微信连接异常: {str(e)}",
            request_info={"webhook_url": webhook_url, "msgtype": "markdown"},
            error=str(e)
        )


async def _test_dingtalk(req: ChannelTestRequest, customer: Customer, start_time: float) -> ChannelTestResponse:
    webhook_url = req.webhook_url
    if not webhook_url:
        if not customer.dingtalk_webhook:
            return ChannelTestResponse(
                success=False,
                channel=req.channel.value,
                duration_ms=int((time.time() - start_time) * 1000),
                message="请提供钉钉Webhook地址，或先在客户信息中配置",
                error="缺少Webhook地址参数"
            )
        webhook_url = customer.dingtalk_webhook

    markdown = """
# 舆情告警 - 连通性测试

**测试说明**: 这是一条连通性测试消息
**测试时间**: {test_time}
**客户名称**: {customer_name}

如果您看到这条消息，说明钉钉告警渠道配置正常。

---
*此消息由舆情告警服务自动发送*
""".format(
        test_time=time.strftime("%Y-%m-%d %H:%M:%S"),
        customer_name=customer.name
    )

    payload = {
        "msgtype": "markdown",
        "markdown": {
            "title": "舆情告警-连通性测试",
            "text": markdown.strip()
        }
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                webhook_url,
                json=payload
            )
            duration_ms = int((time.time() - start_time) * 1000)
            response_body = response.text

            try:
                result = response.json()
            except Exception:
                result = {}

            if result.get("errcode") == 0:
                return ChannelTestResponse(
                    success=True,
                    channel=req.channel.value,
                    duration_ms=duration_ms,
                    message="钉钉测试发送成功",
                    request_info={"webhook_url": webhook_url, "msgtype": "markdown"},
                    response_status=response.status_code,
                    response_body=response_body
                )
            else:
                return ChannelTestResponse(
                    success=False,
                    channel=req.channel.value,
                    duration_ms=duration_ms,
                    message=f"钉钉发送失败: {result.get('errmsg', '未知错误')}",
                    request_info={"webhook_url": webhook_url, "msgtype": "markdown"},
                    response_status=response.status_code,
                    response_body=response_body,
                    error=result.get('errmsg', f"HTTP {response.status_code}")
                )
    except Exception as e:
        duration_ms = int((time.time() - start_time) * 1000)
        return ChannelTestResponse(
            success=False,
            channel=req.channel.value,
            duration_ms=duration_ms,
            message=f"钉钉连接异常: {str(e)}",
            request_info={"webhook_url": webhook_url, "msgtype": "markdown"},
            error=str(e)
        )


async def _test_callback(req: ChannelTestRequest, customer: Customer, start_time: float) -> ChannelTestResponse:
    callback_url = req.callback_url
    if not callback_url:
        if not customer.callback_url:
            return ChannelTestResponse(
                success=False,
                channel=req.channel.value,
                duration_ms=int((time.time() - start_time) * 1000),
                message="请提供回调地址，或先在客户信息中配置",
                error="缺少回调地址参数"
            )
        callback_url = customer.callback_url

    test_data = {
        "event": "channel_test",
        "test_time": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "customer_name": customer.name,
        "message": "这是一条连通性测试回调",
        "alert_no": "TEST-CHANNEL-001",
        "level": "normal",
        "score": 0
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                callback_url,
                headers={
                    "Content-Type": "application/json",
                    "X-Alert-Signature": customer.api_key[:16],
                    "X-Test-Mode": "true"
                },
                json=test_data
            )
            duration_ms = int((time.time() - start_time) * 1000)
            response_body = response.text[:500]

            if 200 <= response.status_code < 300:
                return ChannelTestResponse(
                    success=True,
                    channel=req.channel.value,
                    duration_ms=duration_ms,
                    message=f"回调测试成功 (HTTP {response.status_code})",
                    request_info={"url": callback_url, "method": "POST"},
                    response_status=response.status_code,
                    response_body=response_body
                )
            else:
                return ChannelTestResponse(
                    success=False,
                    channel=req.channel.value,
                    duration_ms=duration_ms,
                    message=f"回调返回异常状态码: HTTP {response.status_code}",
                    request_info={"url": callback_url, "method": "POST"},
                    response_status=response.status_code,
                    response_body=response_body,
                    error=f"HTTP {response.status_code}"
                )
    except Exception as e:
        duration_ms = int((time.time() - start_time) * 1000)
        return ChannelTestResponse(
            success=False,
            channel=req.channel.value,
            duration_ms=duration_ms,
            message=f"回调连接异常: {str(e)}",
            request_info={"url": callback_url, "method": "POST"},
            error=str(e)
        )
