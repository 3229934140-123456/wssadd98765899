import httpx
import json
import time
from datetime import datetime, timedelta

BASE_URL = "http://localhost:8000"
API_PREFIX = "/api/v1"

admin_headers = {}
customer_headers = {}
customer_api_key = ""


def print_section(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}\n")


def demo():
    client = httpx.Client(base_url=BASE_URL, timeout=30.0)

    print_section("1. 系统健康检查")
    try:
        r = client.get("/health")
        print(f"健康检查: {r.status_code} - {json.dumps(r.json(), indent=2, ensure_ascii=False)}")
    except Exception as e:
        print(f"请先启动服务: python main.py, 错误: {e}")
        return

    print_section("2. 创建测试客户")
    customer_data = {
        "name": "测试舆情公司A",
        "callback_url": "http://example.com/webhook/alerts",
        "sms_mobiles": ["13800138000", "13900139000"],
        "wechat_webhook": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=demo",
        "dingtalk_webhook": "https://oapi.dingtalk.com/robot/send?access_token=demo"
    }
    r = client.post(f"{API_PREFIX}/customers", json=customer_data)
    customer = r.json()
    print(f"创建客户: {r.status_code}")
    print(f"客户ID: {customer['id']}")
    print(f"API Key: {customer['api_key']}")

    global customer_api_key, customer_headers
    customer_api_key = customer['api_key']
    customer_headers = {"x-api-key": customer_api_key}

    print_section("3. 创建专属词包（品牌保护）")
    exclusive_package = {
        "name": "品牌词包",
        "package_type": "exclusive",
        "notification_level": "high",
        "weight_multiplier": 1.5,
        "description": "客户品牌相关敏感词",
        "sensitive_words": [
            {"word": "测试公司倒闭", "weight": 3.0},
            {"word": "测试公司质量问题", "weight": 2.5},
            {"word": "测试公司投诉", "weight": 2.0},
            {"word": "测试公司", "weight": 1.0, "regex_pattern": "测试公司(?!\\+正)"}
        ]
    }
    r = client.post(f"{API_PREFIX}/word-packages", json=exclusive_package, headers=customer_headers)
    pkg1 = r.json()
    print(f"创建专属词包: {r.status_code}")
    print(f"词包ID: {pkg1['id']}, 名称: {pkg1['name']}")

    print_section("4. 创建行业词包（金融行业）")
    industry_package = {
        "name": "金融风险词包",
        "package_type": "industry",
        "notification_level": "normal",
        "weight_multiplier": 1.0,
        "description": "金融行业通用风险词",
        "sensitive_words": [
            {"word": "非法集资", "weight": 3.0},
            {"word": "诈骗", "weight": 2.5},
            {"word": "跑路", "weight": 2.5},
            {"word": "逾期", "weight": 1.5},
            {"word": "监管处罚", "weight": 2.0}
        ]
    }
    r = client.post(f"{API_PREFIX}/word-packages", json=industry_package, headers=customer_headers)
    pkg2 = r.json()
    print(f"创建行业词包: {r.status_code}")
    print(f"词包ID: {pkg2['id']}, 名称: {pkg2['name']}")

    print_section("5. 创建临时事件词包（有效期7天）")
    expires_at = (datetime.utcnow() + timedelta(days=7)).isoformat()
    temp_package = {
        "name": "315晚会热点词包",
        "package_type": "temporary",
        "notification_level": "urgent",
        "weight_multiplier": 2.0,
        "description": "315晚会期间临时监测词",
        "expires_at": expires_at,
        "sensitive_words": [
            {"word": "315曝光", "weight": 3.0},
            {"word": "质量门", "weight": 2.5}
        ]
    }
    r = client.post(f"{API_PREFIX}/word-packages", json=temp_package, headers=customer_headers)
    pkg3 = r.json()
    print(f"创建临时词包: {r.status_code}")
    print(f"词包ID: {pkg3['id']}, 名称: {pkg3['name']}")
    print(f"过期时间: {pkg3['expires_at']}")

    print_section("6. 查询所有词包")
    r = client.get(f"{API_PREFIX}/word-packages", headers=customer_headers)
    packages = r.json()
    for pkg in packages:
        print(f"  [{pkg['package_type']}] {pkg['name']} "
              f"(等级: {pkg['notification_level']}, 乘数: {pkg['weight_multiplier']}) "
              f"包含 {len(pkg['sensitive_words'])} 个词")

    print_section("7. 配置告警分发规则")
    rule_all = {
        "name": "紧急告警全渠道推送",
        "min_score": 4.0,
        "notification_level": "high",
        "channels": ["sms", "wechat", "dingtalk", "callback"]
    }
    r = client.post(f"{API_PREFIX}/alert-rules", json=rule_all, headers=customer_headers)
    print(f"规则1: {r.status_code} - {r.json()['name']}")

    rule_wechat = {
        "name": "普通告警仅微信通知",
        "min_score": 1.0,
        "notification_level": "normal",
        "channels": ["wechat", "callback"]
    }
    r = client.post(f"{API_PREFIX}/alert-rules", json=rule_wechat, headers=customer_headers)
    print(f"规则2: {r.status_code} - {r.json()['name']}")

    rule_news = {
        "name": "新闻来源特殊处理",
        "source_type": "news",
        "min_score": 2.0,
        "channels": ["sms", "wechat", "dingtalk", "callback"]
    }
    r = client.post(f"{API_PREFIX}/alert-rules", json=rule_news, headers=customer_headers)
    print(f"规则3: {r.status_code} - {r.json()['name']}")

    print_section("8. 提交监测数据 - 触发高危告警")
    monitor_data1 = {
        "source_type": "news",
        "source_weight": 1.5,
        "title": "突发：测试公司被曝质量问题",
        "content": "近日有消费者投诉测试公司产品存在严重质量问题，"
                   "涉嫌非法集资，多个监管部门已介入调查。"
                   "测试公司方面尚未作出回应。",
        "url": "https://example.com/news/12345",
        "author": "财经记者",
        "publish_time": datetime.utcnow().isoformat()
    }
    r = client.post(f"{API_PREFIX}/monitor/data", json=monitor_data1, headers=customer_headers)
    result1 = r.json()
    print(f"提交数据: {r.status_code}")
    print(f"数据ID: {result1['id']}")
    if result1.get('alert'):
        alert = result1['alert']
        print(f"触发告警: YES")
        print(f"  告警编号: {alert['alert_no']}")
        print(f"  告警分数: {alert['score']}")
        print(f"  告警等级: {alert['notification_level']}")
        print(f"  命中词: {[h['word'] for h in alert['hit_words']]}")
        print(f"  分发渠道: {alert['channels']}")
        alert_no = alert['alert_no']
    else:
        print("触发告警: NO")
        alert_no = None

    print_section("9. 提交监测数据 - 触发普通告警")
    monitor_data2 = {
        "source_type": "weibo",
        "source_weight": 1.0,
        "title": "",
        "content": "有人在说测试公司好像有用户投诉的情况，不知道真假。",
        "url": "https://weibo.com/12345",
        "author": "网友小明",
        "publish_time": datetime.utcnow().isoformat()
    }
    r = client.post(f"{API_PREFIX}/monitor/data", json=monitor_data2, headers=customer_headers)
    result2 = r.json()
    print(f"提交数据: {r.status_code}")
    if result2.get('alert'):
        alert = result2['alert']
        print(f"触发告警: YES (分数: {alert['score']}, 等级: {alert['notification_level']})")
        print(f"  命中词: {[h['word'] for h in alert['hit_words']]}")
        print(f"  分发渠道: {alert['channels']}")
    else:
        print("触发告警: NO")

    print_section("10. 提交监测数据 - 不触发告警")
    monitor_data3 = {
        "source_type": "wechat",
        "source_weight": 0.5,
        "title": "",
        "content": "测试公司今天发布了新产品，用户反馈不错。",
        "url": "https://mp.weixin.qq.com/s/xxx",
        "author": "科技媒体",
        "publish_time": datetime.utcnow().isoformat()
    }
    r = client.post(f"{API_PREFIX}/monitor/data", json=monitor_data3, headers=customer_headers)
    result3 = r.json()
    print(f"提交数据: {r.status_code}")
    print(f"触发告警: {'YES' if result3.get('alert') else 'NO'}")

    print_section("11. 批量提交监测数据")
    batch_data = [
        {
            "source_type": "forum",
            "source_weight": 1.2,
            "content": "测试公司又出问题了，大家小心被骗！",
            "author": "坛友A"
        },
        {
            "source_type": "short_video",
            "source_weight": 1.8,
            "content": "315曝光测试公司质量门事件持续发酵",
            "author": "抖音用户"
        },
        {
            "source_type": "news",
            "source_weight": 1.0,
            "content": "测试公司发布2024年度财报，营收增长20%",
            "author": "证券时报"
        }
    ]
    r = client.post(f"{API_PREFIX}/monitor/data/batch", json=batch_data, headers=customer_headers)
    batch_result = r.json()
    print(f"批量提交: {r.status_code}")
    print(f"总条数: {batch_result['total']}, 生成告警: {batch_result['alert_count']}")
    for res in batch_result['results']:
        if res['alert']:
            print(f"  数据{res['data_id']}: 告警 {res['alert']['alert_no']} "
                  f"(分数: {res['alert']['score']})")
        else:
            print(f"  数据{res['data_id']}: 无告警")

    if alert_no:
        print_section("12. 查询告警详情")
        r = client.get(f"{API_PREFIX}/alerts/{alert_no}", headers=customer_headers)
        alert_detail = r.json()
        print(f"告警编号: {alert_detail['alert_no']}")
        print(f"告警状态: {alert_detail['status']}")
        print(f"命中详情:")
        for hw in alert_detail['hit_words']:
            print(f"  - {hw['word']} (权重: {hw['weight']}, "
                  f"词包: {hw['word_package_name']}, 类型: {hw['package_type']})")
            print(f"    命中位置: {hw['positions']}")

        print_section("13. 查询送达状态")
        time.sleep(1)
        r = client.get(f"{API_PREFIX}/alerts/{alert_no}/delivery-status", headers=customer_headers)
        ds = r.json()
        print(f"总体状态: {ds['overall_status']}")
        for channel, status in ds['delivery_status'].items():
            if isinstance(status, dict):
                print(f"  {channel}: {status.get('status')} "
                      f"(重试: {status.get('retry_count')}次)")
                if status.get('error'):
                    print(f"    错误: {status.get('error')}")

        print_section("14. 确认告警")
        r = client.post(
            f"{API_PREFIX}/alerts/{alert_no}/acknowledge",
            json={"operator": "舆情分析师-张三"},
            headers=customer_headers
        )
        ack_result = r.json()
        print(f"确认状态: {'成功' if ack_result['is_acknowledged'] else '失败'}")
        print(f"确认人: {ack_result['acknowledged_by']}")
        print(f"确认时间: {ack_result['acknowledged_at']}")

        print_section("15. 标记误报（演示）")
        if len(batch_result['results']) >= 2 and batch_result['results'][1]['alert']:
            fp_alert_no = batch_result['results'][1]['alert']['alert_no']
            r = client.post(
                f"{API_PREFIX}/alerts/{fp_alert_no}/false-positive",
                json={"reason": "上下文理解错误，内容为正面报道"},
                headers=customer_headers
            )
            fp_result = r.json()
            print(f"告警 {fp_alert_no} 标记误报: {'成功' if fp_result['is_false_positive'] else '失败'}")
            print(f"误报原因: {fp_result['false_positive_reason']}")

    print_section("16. 查询告警列表")
    r = client.get(f"{API_PREFIX}/alerts?page_size=10", headers=customer_headers)
    alert_list = r.json()
    print(f"总告警数: {alert_list['total']}")
    for item in alert_list['items']:
        status_icon = "✓" if item['is_acknowledged'] else " "
        fp_icon = "⚠" if item['is_false_positive'] else " "
        print(f"  [{status_icon}{fp_icon}] {item['alert_no']} "
              f"| {item['notification_level']:<7} | 分数: {item['score']:<5} "
              f"| 状态: {item['status']:<10} | 命中: {[h['word'] for h in item['hit_words']]}")

    print_section("17. 告警统计汇总")
    r = client.get(f"{API_PREFIX}/alerts/statistics/summary", headers=customer_headers)
    stats = r.json()
    print(f"总告警数: {stats['total']}")
    print(f"按状态: {json.dumps(stats['by_status'], ensure_ascii=False)}")
    print(f"按等级: {json.dumps(stats['by_level'], ensure_ascii=False)}")
    print(f"已确认: {stats['acknowledged']}, 误报: {stats['false_positive']}")
    print(f"待处理: {stats['unacknowledged']}")

    print_section("18. 添加单个敏感词到现有词包")
    new_word = {
        "word": "黑公关",
        "weight": 2.0
    }
    r = client.post(
        f"{API_PREFIX}/word-packages/{pkg1['id']}/words",
        json=new_word,
        headers=customer_headers
    )
    print(f"添加敏感词: {r.status_code} - {r.json()['word']}")

    print_section("19. 查询指定词包的所有敏感词")
    r = client.get(f"{API_PREFIX}/word-packages/{pkg1['id']}/words", headers=customer_headers)
    words = r.json()
    print(f"词包 '{pkg1['name']}' 包含 {len(words)} 个敏感词:")
    for w in words:
        print(f"  - {w['word']} (权重: {w['weight']}, {'启用' if w['is_enabled'] else '禁用'})")

    print("\n" + "="*60)
    print("  演示完成！")
    print("="*60)
    print(f"\nAPI文档: {BASE_URL}/docs")
    print(f"客户API Key: {customer_api_key}")
    print(f"\n请妥善保管API Key，后续调用需在Header中携带:")
    print(f"  x-api-key: {customer_api_key}")

    client.close()


if __name__ == "__main__":
    demo()
