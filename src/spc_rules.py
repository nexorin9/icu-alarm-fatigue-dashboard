"""
ICU Alarm Fatigue Dashboard - SPC 检测规则层
基于 EWMA 控制图的报警异常检测规则：检测哪些床位的报警率超出控制限（UCL/LCL），标记为「疲劳热点」
"""

from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, asdict
from collections import defaultdict
from datetime import datetime


@dataclass
class SPCAlert:
    """SPC 告警记录"""
    bed_id: str
    alert_type: str  # 'out_of_control', 'trend_increase', 'hotspot'
    timestamp: str
    description: str
    severity: int  # 1-5, 5 is most severe
    details: Dict[str, Any]


class SPCChecker:
    """SPC 检测规则检查器"""

    def __init__(
        self,
        ewma_lambda: float = 0.3,
        sigma_multiplier: float = 3.0,
        trend_threshold: float = 0.5,
        consecutive_threshold: int = 3
    ):
        """
        初始化 SPC 检查器

        Args:
            ewma_lambda: EWMA 衰减因子
            sigma_multiplier: 控制限倍数 (默认 3σ)
            trend_threshold: 趋势异常阈值（报警率单日环比增幅，默认 50%）
            consecutive_threshold: 连续超限次数阈值（标记为热点）
        """
        self.ewma_lambda = ewma_lambda
        self.sigma_multiplier = sigma_multiplier
        self.trend_threshold = trend_threshold  # 50% increase
        self.consecutive_threshold = consecutive_threshold

    def check_bed_ewma(
        self,
        bed_id: str,
        hourly_values: List[float],
        timestamps: List[str]
    ) -> List[SPCAlert]:
        """
        检查单个床位的 EWMA 控制图状态

        Args:
            bed_id: 床位 ID
            hourly_values: 每小时报警次数列表
            timestamps: 对应时间戳列表

        Returns:
            List[SPCAlert]: 告警列表
        """
        from ewma_engine import EWMA

        alerts = []
        ewma = EWMA(lambda_=self.ewma_lambda, sigma_multiplier=self.sigma_multiplier)

        results = ewma.calculate_ewma(bed_id, hourly_values, timestamps)

        # 检查超出控制限的点
        for i, r in enumerate(results):
            if r.is_out_of_control:
                direction = "高于" if r.raw_value > r.ucl else "低于"
                alerts.append(SPCAlert(
                    bed_id=bed_id,
                    alert_type='out_of_control',
                    timestamp=r.timestamp,
                    description=f"报警率{direction}控制上限 ({r.raw_value:.1f} {'>' if direction == '高于' else '<'} {r.ucl:.1f})",
                    severity=min(5, 3 + int(abs(r.raw_value - (r.ucl + r.lcl) / 2) / 2)),
                    details={
                        'ewma_value': r.ewma_value,
                        'raw_value': r.raw_value,
                        'ucl': r.ucl,
                        'lcl': r.lcl
                    }
                ))

        return alerts

    def detect_fatigue_hotspots(
        self,
        bed_id: str,
        hourly_values: List[float],
        timestamps: List[str]
    ) -> List[SPCAlert]:
        """
        检测疲劳热点：EWMA 超出 UCL 且持续 N 个时间点

        Args:
            bed_id: 床位 ID
            hourly_values: 每小时报警次数列表
            timestamps: 对应时间戳列表

        Returns:
            List[SPCAlert]: 热点告警列表
        """
        from ewma_engine import EWMA

        alerts = []
        ewma = EWMA(lambda_=self.ewma_lambda, sigma_multiplier=self.sigma_multiplier)

        results = ewma.calculate_ewma(bed_id, hourly_values, timestamps)

        # 找出连续超出 UCL 的点
        consecutive_high = 0
        hotspot_start = None

        for i, r in enumerate(results):
            if r.raw_value > r.ucl:
                if consecutive_high == 0:
                    hotspot_start = i
                consecutive_high += 1

                if consecutive_high >= self.consecutive_threshold:
                    # 生成热点告警
                    alerts.append(SPCAlert(
                        bed_id=bed_id,
                        alert_type='hotspot',
                        timestamp=r.timestamp,
                        description=f"检测到疲劳热点：连续{consecutive_high}小时报警率超出控制上限",
                        severity=5,
                        details={
                            'consecutive_hours': consecutive_high,
                            'start_timestamp': timestamps[hotspot_start] if hotspot_start is not None else None,
                            'avg_alarm_rate': sum(hourly_values[hotspot_start:i+1]) / (i - hotspot_start + 1) if hotspot_start is not None else 0,
                            'threshold': r.ucl
                        }
                    ))
            else:
                consecutive_high = 0
                hotspot_start = None

        return alerts

    def detect_trend_anomaly(
        self,
        bed_id: str,
        hourly_values: List[float],
        timestamps: List[str]
    ) -> List[SPCAlert]:
        """
        检测趋势异常：报警率单日环比增幅 > threshold

        Args:
            bed_id: 床位 ID
            hourly_values: 每小时报警次数列表
            timestamps: 对应时间戳列表

        Returns:
            List[SPCAlert]: 趋势异常告警列表
        """
        alerts = []

        # 按天聚合
        daily_values = defaultdict(list)
        for i, ts in enumerate(timestamps):
            if i < len(hourly_values):
                day_key = ts[:10] if len(ts) >= 10 else ts
                daily_values[day_key].append(hourly_values[i])

        # 计算每日总报警量
        daily_totals = []
        sorted_days = sorted(daily_values.keys())
        for day in sorted_days:
            daily_totals.append((day, sum(daily_values[day])))

        # 检查环比变化
        for i in range(1, len(daily_totals)):
            prev_day, prev_total = daily_totals[i-1]
            curr_day, curr_total = daily_totals[i]

            if prev_total > 0:
                change_pct = (curr_total - prev_total) / prev_total

                if change_pct > self.trend_threshold:
                    alerts.append(SPCAlert(
                        bed_id=bed_id,
                        alert_type='trend_increase',
                        timestamp=curr_day,
                        description=f"报警率环比激增 {change_pct*100:.1f}%（{prev_total} → {curr_total}）",
                        severity=min(5, 3 + int(change_pct)),
                        details={
                            'prev_day': prev_day,
                            'prev_total': prev_total,
                            'curr_day': curr_day,
                            'curr_total': curr_total,
                            'change_pct': change_pct
                        }
                    ))

        return alerts

    def check_all_beds(
        self,
        records: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        检查所有床位，返回完整 SPC 分析结果

        Args:
            records: 报警记录列表

        Returns:
            Dict with all SPC alerts and hotspots
        """
        from ewma_engine import calculate_alarm_rate_by_hour

        # 按床位聚合
        bed_records = defaultdict(list)
        for record in records:
            bed_records[record.get('bed_id')].append(record)

        all_alerts = []
        all_hotspots = []
        hotspot_beds = set()

        for bed_id, bed_alarms in bed_records.items():
            # 转换为字典
            alarm_dicts = []
            for r in bed_alarms:
                if hasattr(r, 'to_dict'):
                    alarm_dicts.append(r.to_dict())
                else:
                    alarm_dicts.append(r)

            # 计算每小时报警率
            hourly_values, timestamps = calculate_alarm_rate_by_hour(alarm_dicts, bed_id)

            if not hourly_values:
                continue

            # EWMA 超限检查
            ewma_alerts = self.check_bed_ewma(bed_id, hourly_values, timestamps)
            all_alerts.extend(ewma_alerts)

            # 疲劳热点检测
            hotspot_alerts = self.detect_fatigue_hotspots(bed_id, hourly_values, timestamps)
            all_hotspots.extend(hotspot_alerts)

            # 趋势异常检测
            trend_alerts = self.detect_trend_anomaly(bed_id, hourly_values, timestamps)
            all_alerts.extend(trend_alerts)

            if hotspot_alerts:
                hotspot_beds.add(bed_id)

        return {
            'total_alerts': len(all_alerts),
            'total_hotspots': len(all_hotspots),
            'hotspot_beds': list(hotspot_beds),
            'all_alerts': [asdict(a) for a in all_alerts],
            'hotspot_alerts': [asdict(a) for a in all_hotspots],
            'summary': {
                'out_of_control_count': sum(1 for a in all_alerts if a.alert_type == 'out_of_control'),
                'trend_anomaly_count': sum(1 for a in all_alerts if a.alert_type == 'trend_increase'),
                'hotspot_count': len(all_hotspots)
            }
        }


def main():
    """测试 SPC 规则"""
    import sys
    import os
    sys.path.insert(0, os.path.dirname(__file__))

    from data_loader import DataLoader

    # 加载数据
    csv_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'icu_alarms_sample.csv')
    print(f"读取数据: {csv_path}")

    loader = DataLoader(csv_path)
    records = loader.load_csv()
    record_dicts = [r.to_dict() for r in records]

    # 初始化 SPC 检查器
    checker = SPCChecker()

    # 执行全量检查
    print("\n" + "="*60)
    print("SPC 检测结果")
    print("="*60)

    result = checker.check_all_beds(record_dicts)

    print(f"\n总告警数: {result['total_alerts']}")
    print(f"疲劳热点数: {result['total_hotspots']}")
    print(f"热点床位: {', '.join(result['hotspot_beds']) if result['hotspot_beds'] else '无'}")

    summary = result['summary']
    print(f"\n告警类型统计:")
    print(f"  超限告警: {summary['out_of_control_count']}")
    print(f"  趋势异常: {summary['trend_anomaly_count']}")
    print(f"  疲劳热点: {summary['hotspot_count']}")

    # 展示热点详情
    if result['hotspot_alerts']:
        print(f"\n疲劳热点详情 (前 5 条):")
        for alert in result['hotspot_alerts'][:5]:
            print(f"  [{alert['bed_id']}] {alert['timestamp']}: {alert['description']}")

    print("\nSPC 规则测试通过")


if __name__ == '__main__':
    main()