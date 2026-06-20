from sqlalchemy.orm import Session
from typing import List, Tuple, Optional, Dict, Any
import re
from datetime import datetime
from models import Customer, WordPackage, SensitiveWord, AlertRule, MonitoredData, Alert, AlertTask
from schemas import HitWordInfo, NotificationLevel, ChannelType, AlertStatus
from dependencies import generate_alert_no, level_to_score


class AlertEngine:
    def __init__(self, db: Session):
        self.db = db

    def detect_hits(self, customer_id: int, content: str) -> List[HitWordInfo]:
        now = datetime.utcnow()
        packages = self.db.query(WordPackage).filter(
            WordPackage.customer_id == customer_id,
            WordPackage.is_enabled == True
        ).all()

        active_packages = []
        for pkg in packages:
            if pkg.expires_at and pkg.expires_at < now:
                pkg.is_enabled = False
                self.db.commit()
                continue
            active_packages.append(pkg)

        hits = []
        for pkg in active_packages:
            words = self.db.query(SensitiveWord).filter(
                SensitiveWord.word_package_id == pkg.id,
                SensitiveWord.is_enabled == True
            ).all()

            for word in words:
                positions = []
                if word.regex_pattern:
                    try:
                        pattern = re.compile(word.regex_pattern, re.IGNORECASE)
                        for match in pattern.finditer(content):
                            positions.append(match.start())
                    except re.error:
                        continue
                else:
                    idx = 0
                    while True:
                        pos = content.find(word.word, idx)
                        if pos == -1:
                            break
                        positions.append(pos)
                        idx = pos + len(word.word)

                if positions:
                    effective_weight = word.weight * pkg.weight_multiplier
                    hits.append(HitWordInfo(
                        word=word.word,
                        word_package_id=pkg.id,
                        word_package_name=pkg.name,
                        package_type=pkg.package_type,
                        weight=effective_weight,
                        positions=positions
                    ))

        return hits

    def calculate_score(self, hits: List[HitWordInfo], source_weight: float) -> Tuple[float, NotificationLevel]:
        if not hits:
            return 0.0, NotificationLevel.LOW

        base_score = sum(hit.weight * len(hit.positions) for hit in hits)
        total_score = base_score * source_weight

        max_level_score = max(level_to_score(
            self.db.query(WordPackage).filter(WordPackage.id == hit.word_package_id).first().notification_level
        ) for hit in hits)

        if total_score >= 8.0 or max_level_score >= 4:
            level = NotificationLevel.URGENT
        elif total_score >= 4.0 or max_level_score >= 3:
            level = NotificationLevel.HIGH
        elif total_score >= 2.0 or max_level_score >= 2:
            level = NotificationLevel.NORMAL
        else:
            level = NotificationLevel.LOW

        return round(total_score, 2), level

    def match_rules(
        self,
        customer_id: int,
        source_type: str,
        score: float,
        calculated_level: NotificationLevel
    ) -> Tuple[List[ChannelType], Optional[NotificationLevel]]:
        rules = self.db.query(AlertRule).filter(
            AlertRule.customer_id == customer_id,
            AlertRule.is_enabled == True
        ).all()

        matched_channels = set()
        matched_level = None

        for rule in rules:
            if rule.source_type and rule.source_type != source_type:
                continue

            if score < rule.min_score:
                continue

            if rule.notification_level:
                rule_level_score = level_to_score(rule.notification_level)
                calc_level_score = level_to_score(calculated_level)
                if calc_level_score < rule_level_score:
                    continue

            for channel in rule.channels:
                matched_channels.add(ChannelType(channel))

            if rule.notification_level:
                current_level_score = level_to_score(matched_level) if matched_level else 0
                rule_level_score = level_to_score(rule.notification_level)
                if rule_level_score > current_level_score:
                    matched_level = NotificationLevel(rule.notification_level)

        if not matched_channels:
            matched_channels = {ChannelType.CALLBACK}

        final_level = matched_level or calculated_level
        return sorted(matched_channels, key=lambda c: c.value), final_level

    def generate_alert(
        self,
        customer: Customer,
        monitored_data: MonitoredData,
        hits: List[HitWordInfo],
        score: float,
        notification_level: NotificationLevel,
        channels: List[ChannelType]
    ) -> Alert:
        alert_no = generate_alert_no()

        hit_dicts = [h.model_dump() for h in hits]

        alert = Alert(
            customer_id=customer.id,
            monitored_data_id=monitored_data.id,
            alert_no=alert_no,
            hit_words=hit_dicts,
            score=score,
            notification_level=notification_level,
            channels=[c.value for c in channels],
            status=AlertStatus.PENDING,
            delivery_status={}
        )

        self.db.add(alert)
        self.db.flush()

        available_channels = []
        for ch in channels:
            if ch == ChannelType.SMS and customer.sms_mobiles:
                available_channels.append(ch)
            elif ch == ChannelType.WECHAT and customer.wechat_webhook:
                available_channels.append(ch)
            elif ch == ChannelType.DINGTALK and customer.dingtalk_webhook:
                available_channels.append(ch)
            elif ch == ChannelType.CALLBACK and customer.callback_url:
                available_channels.append(ch)

        for ch in available_channels:
            task = AlertTask(
                alert_id=alert.id,
                channel=ch.value,
                status=AlertStatus.PENDING
            )
            self.db.add(task)
            alert.delivery_status[ch.value] = {
                "status": "pending",
                "retry_count": 0
            }

        self.db.commit()
        self.db.refresh(alert)

        return alert

    def process_monitored_data(self, customer: Customer, data: MonitoredData) -> Optional[Alert]:
        hits = self.detect_hits(customer.id, data.content)
        if not hits:
            return None

        score, calc_level = self.calculate_score(hits, data.source_weight)
        channels, final_level = self.match_rules(
            customer.id,
            data.source_type,
            score,
            calc_level
        )

        alert = self.generate_alert(customer, data, hits, score, final_level, channels)
        return alert
