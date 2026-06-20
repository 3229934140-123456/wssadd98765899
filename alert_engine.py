from sqlalchemy.orm import Session
from typing import List, Tuple, Optional, Dict, Any
import re
from datetime import datetime, timedelta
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

    def _is_in_quiet_hours(self, rule: AlertRule, check_time: datetime = None) -> bool:
        if not rule.quiet_hours_enabled:
            return False

        check_time = check_time or datetime.utcnow()
        current_hm = check_time.strftime("%H:%M")

        start = rule.quiet_hours_start or "22:00"
        end = rule.quiet_hours_end or "08:00"

        if start <= end:
            return start <= current_hm <= end
        else:
            return current_hm >= start or current_hm <= end

    def _level_should_bypass_quiet_hours(self, rule: AlertRule, level: NotificationLevel) -> bool:
        if not rule.quiet_hours_level_bypass:
            return False
        bypass_score = level_to_score(rule.quiet_hours_level_bypass)
        current_score = level_to_score(level)
        return current_score >= bypass_score

    def match_rules(
        self,
        customer_id: int,
        source_type: str,
        score: float,
        calculated_level: NotificationLevel
    ) -> Tuple[List[ChannelType], Optional[NotificationLevel], Optional[AlertRule]]:
        rules = self.db.query(AlertRule).filter(
            AlertRule.customer_id == customer_id,
            AlertRule.is_enabled == True
        ).order_by(AlertRule.priority.desc(), AlertRule.id.asc()).all()

        matched_channels = set()
        matched_level = None
        best_rule = None
        highest_priority = -1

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

            channel_list = rule.channels or []
            for ch in channel_list:
                matched_channels.add(ChannelType(ch))

            if rule.notification_level:
                current_level_score = level_to_score(matched_level) if matched_level else 0
                rule_level_score = level_to_score(rule.notification_level)
                if rule_level_score > current_level_score:
                    matched_level = NotificationLevel(rule.notification_level)

            if rule.priority > highest_priority:
                highest_priority = rule.priority
                best_rule = rule

        if not matched_channels:
            matched_channels = {ChannelType.CALLBACK}

        final_level = matched_level or calculated_level
        return sorted(matched_channels, key=lambda c: c.value), final_level, best_rule

    def generate_alert(
        self,
        customer: Customer,
        monitored_data: MonitoredData,
        hits: List[HitWordInfo],
        score: float,
        notification_level: NotificationLevel,
        channels: List[ChannelType],
        applied_rule: Optional[AlertRule] = None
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
            applied_rule_id=applied_rule.id if applied_rule else None,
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

        now = datetime.utcnow()
        max_retries = 3
        next_retry_at = None

        if applied_rule and applied_rule.quiet_hours_enabled:
            if self._is_in_quiet_hours(applied_rule, now):
                if not self._level_should_bypass_quiet_hours(applied_rule, notification_level):
                    next_retry_at = self._get_quiet_hours_end_time(applied_rule, now)

        for ch in available_channels:
            task = AlertTask(
                alert_id=alert.id,
                channel=ch.value,
                status=AlertStatus.PENDING,
                max_retries=max_retries,
                next_retry_at=next_retry_at
            )
            self.db.add(task)
            alert.delivery_status[ch.value] = {
                "status": "pending",
                "retry_count": 0,
                "max_retries": max_retries,
                "delayed": next_retry_at is not None,
                "next_retry_at": next_retry_at.isoformat() if next_retry_at else None,
                "is_escalation": False
            }

        self.db.commit()
        self.db.refresh(alert)

        return alert

    def _get_quiet_hours_end_time(self, rule: AlertRule, now: datetime) -> datetime:
        end_hm = rule.quiet_hours_end or "08:00"
        end_h, end_m = map(int, end_hm.split(":"))

        result = now.replace(hour=end_h, minute=end_m, second=0, microsecond=0)

        start_hm = rule.quiet_hours_start or "22:00"
        current_hm = now.strftime("%H:%M")

        if start_hm > end_hm:
            if current_hm >= start_hm:
                result = result + timedelta(days=1)
        else:
            if current_hm >= start_hm and current_hm < end_hm:
                pass
            else:
                result = result + timedelta(days=1)

        return result

    def process_monitored_data(self, customer: Customer, data: MonitoredData) -> Optional[Alert]:
        hits = self.detect_hits(customer.id, data.content)
        if not hits:
            return None

        score, calc_level = self.calculate_score(hits, data.source_weight)
        channels, final_level, best_rule = self.match_rules(
            customer.id,
            data.source_type,
            score,
            calc_level
        )

        alert = self.generate_alert(customer, data, hits, score, final_level, channels, best_rule)
        return alert
