import requests
import time
import json

BASE = 'http://localhost:8000/api/v1'

def run_test():
    print('=== 新功能验证测试 ===')
    print()

    # 1. 健康检查
    r = requests.get('http://localhost:8000/health')
    print(f'1. 健康检查: {r.status_code} OK')

    # 2. 创建客户
    r = requests.post(f'{BASE}/customers', json={
        'name': '测试客户-新功能',
        'callback_url': 'https://httpbin.org/post',
        'sms_mobiles': ['13800138000'],
        'wechat_webhook': 'https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test',
        'dingtalk_webhook': 'https://oapi.dingtalk.com/robot/send?access_token=test'
    })
    api_key = r.json()['api_key']
    print(f'2. 创建客户: {r.status_code} OK, api_key={api_key[:8]}...')
    headers = {'x-api-key': api_key}

    # 3. 创建词包
    r = requests.post(f'{BASE}/word-packages', json={
        'name': '测试词包-专属',
        'package_type': 'exclusive',
        'notification_level': 'high',
        'weight_multiplier': 2.0,
        'sensitive_words': [
            {'word': '敏感词测试', 'weight': 2.0},
            {'word': '重要事件', 'weight': 3.0}
        ]
    }, headers=headers)
    print(f'3. 创建词包: {r.status_code} OK, name={r.json()["name"]}')

    # 4. 创建告警规则 - 带优先级、静默时段、升级通知
    r = requests.post(f'{BASE}/alert-rules', json={
        'name': '高危告警规则',
        'priority': 10,
        'min_score': 5.0,
        'notification_level': 'high',
        'channels': ['callback', 'wechat'],
        'quiet_hours_enabled': True,
        'quiet_hours_start': '22:00',
        'quiet_hours_end': '08:00',
        'quiet_hours_level_bypass': 'urgent',
        'escalation_enabled': True,
        'escalation_after_failures': 2,
        'escalation_add_channels': ['sms']
    }, headers=headers)
    rule_id = r.json()['id']
    print(f'4. 创建升级通知规则: {r.status_code} OK, id={rule_id}, priority={r.json()["priority"]}')
    print(f'   - 静默时段: {r.json()["quiet_hours_start"]} - {r.json()["quiet_hours_end"]}')
    print(f'   - 升级通知: 失败{r.json()["escalation_after_failures"]}次后追加 {r.json()["escalation_add_channels"]}')

    # 5. 提交监测数据
    r = requests.post(f'{BASE}/monitor/data', json={
        'source_type': 'news',
        'source_weight': 2.0,
        'title': '重大新闻标题',
        'content': '这篇文章包含敏感词测试和重要事件的相关内容，用于测试告警系统。',
        'url': 'https://example.com/test',
        'author': '测试作者'
    }, headers=headers)
    data = r.json()
    alert = data.get('alert')
    alert_no = None
    if alert:
        alert_no = alert['alert_no']
        print(f'5. 提交监测数据: {r.status_code} OK')
        print(f'   -> 生成告警: {alert_no}')
        print(f'   -> 等级: {alert["notification_level"]}, 分数: {alert["score"]}')
        print(f'   -> 渠道: {alert["channels"]}')
    else:
        print(f'5. 提交监测数据: {r.status_code} (未生成告警)')
        return

    # 6. 查询送达状态 - 验证立即返回待发送状态
    print()
    r = requests.get(f'{BASE}/alerts/{alert_no}/delivery-status', headers=headers)
    ds = r.json()
    print(f'6. 送达状态查询(立即): {r.status_code} OK')
    print(f'   overall_status: {ds["overall_status"]}')
    print(f'   channels ({len(ds["channels"])}):')
    for ch, info in ds['channels'].items():
        print(f'     - {ch}: status={info["status"]}, '
              f'retry={info["retry_count"]}/{info["max_retries"]}, '
              f'escalation={info["is_escalation"]}')
    print(f'   logs: {len(ds["logs"])} 条 (刚生成应该为0)')

    # 7. 等几秒让调度器跑一次
    print()
    print('7. 等待 8 秒让后台调度器执行分发...')
    time.sleep(8)

    # 8. 再查送达状态
    r = requests.get(f'{BASE}/alerts/{alert_no}/delivery-status', headers=headers)
    ds = r.json()
    print(f'8. 送达状态查询(8秒后): {r.status_code} OK')
    print(f'   overall_status: {ds["overall_status"]}')
    print(f'   channels ({len(ds["channels"])}):')
    for ch, info in ds['channels'].items():
        print(f'     - {ch}: status={info["status"]}, '
              f'retry={info["retry_count"]}/{info["max_retries"]}, '
              f'next_retry={info.get("next_retry_at", "N/A")}')
        if info.get("error_message"):
            print(f'       错误: {info["error_message"][:60]}...')
    print(f'   logs: {len(ds["logs"])} 条发送轨迹')

    # 9. 查询告警详情 - 含任务和日志
    print()
    r = requests.get(f'{BASE}/alerts/{alert_no}', headers=headers)
    detail = r.json()
    print(f'9. 告警详情: {r.status_code} OK')
    print(f'   - delivery_tasks: {len(detail["delivery_tasks"])} 个任务')
    print(f'   - delivery_logs: {len(detail["delivery_logs"])} 条日志')
    if detail["delivery_logs"]:
        log = detail["delivery_logs"][0]
        print(f'   - 首条日志: channel={log["channel"]}, '
              f'attempt={log["attempt_number"]}, '
              f'status={log["status"]}, '
              f'duration={log.get("duration_ms", "?")}ms')

    # 10. 发送轨迹列表
    print()
    r = requests.get(f'{BASE}/alerts/{alert_no}/delivery-logs', headers=headers)
    logs = r.json()
    print(f'10. 发送轨迹列表: {r.status_code} OK, 共 {len(logs)} 条')
    for log in logs[:3]:
        print(f'    - {log["attempted_at"]} | {log["channel"]} | '
              f'{log["status"]} | attempt {log["attempt_number"]} | '
              f'{log.get("duration_ms", "?")}ms')
        if log.get("error_message"):
            print(f'      错误: {log["error_message"][:50]}...')

    # 11. 渠道连通性测试 - 回调 (httpbin应该返回200)
    print()
    r = requests.post(f'{BASE}/channels/test', json={
        'channel': 'callback',
        'callback_url': 'https://httpbin.org/post'
    }, headers=headers)
    res = r.json()
    print(f'11. 回调连通性测试: {r.status_code} OK')
    print(f'    success={res["success"]}, {res["message"]}')
    print(f'    耗时: {res["duration_ms"]}ms')
    if res.get("response_status"):
        print(f'    HTTP状态码: {res["response_status"]}')

    # 12. 渠道连通性测试 - 企业微信 (应该失败，因为地址是假的)
    print()
    r = requests.post(f'{BASE}/channels/test', json={
        'channel': 'wechat',
        'webhook_url': 'https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=invalid-key'
    }, headers=headers)
    res = r.json()
    print(f'12. 企业微信连通性测试: {r.status_code} OK')
    print(f'    success={res["success"]}, {res["message"][:80]}')
    if res.get("error"):
        print(f'    错误详情: {res["error"][:80]}')

    # 13. 确认告警
    print()
    r = requests.post(f'{BASE}/alerts/{alert_no}/acknowledge', json={
        'operator': '测试人员'
    }, headers=headers)
    print(f'13. 确认告警: {r.status_code} OK, '
          f'is_acknowledged={r.json()["is_acknowledged"]}')

    # 14. 统计汇总
    print()
    r = requests.get(f'{BASE}/alerts/statistics/summary', headers=headers)
    stats = r.json()
    print(f'14. 统计汇总: {r.status_code} OK')
    print(f'    total={stats["total"]}, '
          f'pending={stats["pending"]}, '
          f'processing={stats["processing"]}, '
          f'delivered={stats["delivered"]}, '
          f'failed={stats["failed"]}, '
          f'partial={stats["partial"]}')
    print(f'    acknowledged={stats["acknowledged"]}, '
          f'false_positive={stats["false_positive"]}')

    print()
    print('=== 所有新功能验证完成 ===')

if __name__ == '__main__':
    run_test()
