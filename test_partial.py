import requests
import time

BASE = 'http://localhost:8000/api/v1'

def test_partial_status():
    print('=== Partial 状态快速验证 ===')
    print()

    # 创建客户
    r = requests.post(f'{BASE}/customers', json={
        'name': 'Partial测试客户',
        'callback_url': 'https://httpbin.org/post',
        'wechat_webhook': 'https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test-bad-key'
    })
    api_key = r.json()['api_key']
    headers = {'x-api-key': api_key}
    print(f'1. 创建客户 OK, api_key={api_key[:8]}...')

    # 创建词包
    requests.post(f'{BASE}/word-packages', json={
        'name': '测试词包',
        'package_type': 'exclusive',
        'notification_level': 'high',
        'sensitive_words': [{'word': '敏感测试'}]
    }, headers=headers)
    print('2. 创建词包 OK')

    # 创建规则
    requests.post(f'{BASE}/alert-rules', json={
        'name': '默认规则',
        'channels': ['callback', 'wechat']
    }, headers=headers)
    print('3. 创建规则 OK')

    # 提交数据
    r = requests.post(f'{BASE}/monitor/data', json={
        'source_type': 'news',
        'content': '这条新闻包含敏感测试内容'
    }, headers=headers)
    alert_no = r.json()['alert']['alert_no']
    print(f'4. 提交数据 OK, alert_no={alert_no}')

    # 立即查一次状态
    r = requests.get(f'{BASE}/alerts/{alert_no}/delivery-status', headers=headers)
    ds = r.json()
    print(f'5. 立即查询: overall={ds["overall_status"]}')
    for ch, info in ds['channels'].items():
        print(f'   - {ch}: {info["status"]}')

    # 等调度器跑一轮
    print()
    print('6. 等待 7 秒让调度器运行...')
    time.sleep(7)

    # 再查
    r = requests.get(f'{BASE}/alerts/{alert_no}/delivery-status', headers=headers)
    ds = r.json()
    print()
    print(f'7. 再次查询: overall={ds["overall_status"]}')
    for ch, info in ds['channels'].items():
        print(f'   - {ch}: {info["status"]}, retry={info["retry_count"]}/{info["max_retries"]}')
        if info.get('error_message'):
            print(f'     错误: {info["error_message"][:50]}...')
    print(f'   日志数: {len(ds["logs"])}')

    # 期望结果：
    # - callback (httpbin.org): 应该成功
    # - wechat (假地址): 应该失败
    # - overall 应该是 partial

    print()
    if ds['overall_status'] == 'partial':
        print('✅ SUCCESS: overall_status 是 partial，符合预期!')
    else:
        print(f'❌ FAIL: overall_status 是 {ds["overall_status"]}，期望 partial')

    print()
    print('=== 验证结束 ===')

if __name__ == '__main__':
    test_partial_status()
