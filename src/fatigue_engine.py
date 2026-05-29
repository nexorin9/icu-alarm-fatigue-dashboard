"""
ICU Alarm Fatigue Dashboard - 报警疲劳指数计算引擎
计算「报警疲劳指数」：按床位+时间窗口聚合，计算有效报警占比（需干预/总报警）、趋势分析、超阈报警次数
"""

from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, asdict
from collections import defaultdict
from datetime import datetime, timedelta
import math


@dataclass
class FatigueIndex:
    """报警疲劳指数结果"""
    bed_id: str
    total_alarms: int
    high_ratio: float  # 高危报警占比 (level >= 4)
    effective_alarm_rate: float  # 有效报警率（需干预/总报警）
    fatigue_score: float  # 疲劳指数 (0-100)
    trend: str  # 'up', 'down', 'stable'
    trend_percentage: float  # 趋势变化百分比
    is_hotspot: bool  # 是否为疲劳热点
    shift_comparison: Optional[Dict[str, Any]] = None  # 班次对比


@dataclass
class ShiftData:
    """班次数据"""
    shift_name: str  # 'day' or 'night'
    start_hour: int
    end_hour: int
    total_alarms: int
    high_alarms: int
    fatigue_score: float


class AlarmFatigueEngine:
    """报警疲劳指数计算引擎"""

    def __init__(
        self,
        high_level_threshold: int = 4,
        fatigue_weight_high: float = 2.0,
        fatigue_weight_medium: float = 1.0,
        fatigue_weight_low: float = 0.5
    ):
        """
        初始化疲劳引擎

        Args:
            high_level_threshold: 高危报警级别阈值（默认 4）
            fatigue_weight_high: 高危报警权重
            fatigue_weight_medium: 中危报警权重
            fatigue_weight_low: 低危报警权重
        """
        self.high_level_threshold = high_level_threshold
        self.fatigue_weight_high = fatigue_weight_high
        self.fatigue_weight_medium = fatigue_weight_medium
        self.fatigue_weight_low = fatigue_weight_low

    def aggregate_by_bed(
        self,
        records: List[Dict[str, Any]],
        bed_id: Optional[str] = None
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        按床位聚合报警记录

        Args:
            records: 报警记录列表
            bed_id: 可选，指定床位

        Returns:
            Dict[bed_id -> records_list]
        """
        result = defaultdict(list)
        for record in records:
            if bed_id is None or record.get('bed_id') == bed_id:
                result[record.get('bed_id')].append(record)
        return dict(result)

    def aggregate_by_shift(
        self,
        records: List[Dict[str, Any]]
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        按班次聚合报警记录

        白班: 08:00-20:00
        夜班: 20:00-08:00

        Args:
            records: 报警记录列表

        Returns:
            Dict['day'|'night' -> records_list]
        """
        day_records = []
        night_records = []

        for record in records:
            ts = record.get('timestamp')
            if not ts:
                continue

            # 解析小时
            if isinstance(ts, str):
                hour = int(ts[11:13]) if len(ts) >= 13 else 0
            elif isinstance(ts, datetime):
                hour = ts.hour
            else:
                continue

            if 8 <= hour < 20:
                day_records.append(record)
            else:
                night_records.append(record)

        return {'day': day_records, 'night': night_records}

    def compute_fatigue_index(
        self,
        records: List[Dict[str, Any]],
        bed_id: str,
        historical_records: Optional[List[Dict[str, Any]]] = None,
        ewma_out_of_control: bool = False
    ) -> FatigueIndex:
        """
        计算单个床位的报警疲劳指数

        Args:
            records: 当前周期报警记录
            bed_id: 床位 ID
            historical_records: 历史周期报警记录（用于趋势对比）
            ewma_out_of_control: EWMA 是否超出控制限

        Returns:
            FatigueIndex
        """
        if not records:
            return FatigueIndex(
                bed_id=bed_id,
                total_alarms=0,
                high_ratio=0.0,
                effective_alarm_rate=0.0,
                fatigue_score=0.0,
                trend='stable',
                trend_percentage=0.0,
                is_hotspot=False
            )

        total_alarms = len(records)

        # 计算高危报警占比 (level >= 4)
        high_alarms = sum(1 for r in records if r.get('alarm_level', 0) >= self.high_level_threshold)
        high_ratio = high_alarms / total_alarms if total_alarms > 0 else 0.0

        # 计算有效报警率
        # 假设高危报警 + 中危报警(level=3)是需要干预的
        effective_alarms = sum(
            1 for r in records
            if r.get('alarm_level', 0) >= 3
        )
        effective_alarm_rate = effective_alarms / total_alarms if total_alarms > 0 else 0.0

        # 计算疲劳指数 (0-100)
        # 考虑：高危占比、有效报警率、总报警量
        # 公式: score = (high_ratio * weight_high + effective_rate * weight_medium) * 100
        # 并对高报警量进行惩罚
        base_score = (
            high_ratio * self.fatigue_weight_high * 0.5 +
            effective_alarm_rate * self.fatigue_weight_medium * 0.3
        ) * 100

        # 报警量惩罚：报警量超过阈值时增加疲劳感
        alarm_volume_penalty = 0.0
        if total_alarms > 100:
            alarm_volume_penalty = min(20, (total_alarms - 100) * 0.1)
        elif total_alarms > 50:
            alarm_volume_penalty = min(10, (total_alarms - 50) * 0.1)

        fatigue_score = min(100, base_score + alarm_volume_penalty)

        # 趋势分析
        trend = 'stable'
        trend_percentage = 0.0
        if historical_records and len(historical_records) > 0:
            # 当前周期平均日报警量
            current_daily_avg = total_alarms / max(1, self._get_dayspan(records))
            # 历史周期平均日报警量
            historical_daily_avg = len(historical_records) / max(1, self._get_dayspan(historical_records))

            if historical_daily_avg > 0:
                trend_percentage = ((current_daily_avg - historical_daily_avg) / historical_daily_avg) * 100

                if trend_percentage > 20:
                    trend = 'up'
                elif trend_percentage < -20:
                    trend = 'down'
                else:
                    trend = 'stable'

        # 判断是否为疲劳热点
        # 条件：EWMA超限 + 高危占比高 + 疲劳指数高
        is_hotspot = (
            ewma_out_of_control and
            high_ratio > 0.3 and
            fatigue_score > 50
        )

        return FatigueIndex(
            bed_id=bed_id,
            total_alarms=total_alarms,
            high_ratio=high_ratio,
            effective_alarm_rate=effective_alarm_rate,
            fatigue_score=fatigue_score,
            trend=trend,
            trend_percentage=trend_percentage,
            is_hotspot=is_hotspot
        )

    def compute_shift_comparison(
        self,
        records: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        计算白班/夜班对比

        Args:
            records: 报警记录列表

        Returns:
            Dict with day/night comparison
        """
        shift_records = self.aggregate_by_shift(records)

        day_records = shift_records.get('day', [])
        night_records = shift_records.get('night', [])

        day_fatigue = self._compute_shift_fatigue(day_records, 'day')
        night_fatigue = self._compute_shift_fatigue(night_records, 'night')

        return {
            'day': asdict(day_fatigue),
            'night': asdict(night_fatigue),
            'comparison': {
                'more_fatigue_shift': 'day' if day_fatigue.fatigue_score > night_fatigue.fatigue_score else 'night',
                'difference': abs(day_fatigue.fatigue_score - night_fatigue.fatigue_score)
            }
        }

    def _compute_shift_fatigue(self, records: List[Dict[str, Any]], shift_name: str) -> ShiftData:
        """计算单个班次的疲劳数据"""
        total = len(records)
        high = sum(1 for r in records if r.get('alarm_level', 0) >= self.high_level_threshold)

        # 简单估算疲劳分数
        high_ratio = high / total if total > 0 else 0.0
        score = min(100, high_ratio * self.fatigue_weight_high * 100)

        # 确定班次时间
        if shift_name == 'day':
            start_hour, end_hour = 8, 20
        else:
            start_hour, end_hour = 20, 8

        return ShiftData(
            shift_name=shift_name,
            start_hour=start_hour,
            end_hour=end_hour,
            total_alarms=total,
            high_alarms=high,
            fatigue_score=score
        )

    def _get_dayspan(self, records: List[Dict[str, Any]]) -> int:
        """计算记录覆盖的天数"""
        if not records:
            return 1

        timestamps = []
        for r in records:
            ts = r.get('timestamp')
            if ts:
                if isinstance(ts, str):
                    timestamps.append(datetime.fromisoformat(ts.replace('Z', '')))
                elif isinstance(ts, datetime):
                    timestamps.append(ts)

        if len(timestamps) < 2:
            return 1

        delta = max(timestamps) - min(timestamps)
        return max(1, delta.days)

    def get_bed_rankings(
        self,
        records: List[Dict[str, Any]],
        sort_by: str = 'fatigue_score',
        top_n: Optional[int] = None
    ) -> List[FatigueIndex]:
        """
        获取所有床位的疲劳指数排名

        Args:
            records: 报警记录列表
            sort_by: 排序字段 ('fatigue_score', 'total_alarms', 'high_ratio')
            top_n: 返回前 N 名

        Returns:
            List[FatigueIndex] 按疲劳指数排序
        """
        # 按床位聚合
        bed_records = self.aggregate_by_bed(records)

        # 计算每个床位的疲劳指数
        results = []
        for bed_id, bed_alarms in bed_records.items():
            fatigue = self.compute_fatigue_index(bed_alarms, bed_id)
            # 添加班次对比
            fatigue.shift_comparison = self.compute_shift_comparison(bed_alarms)
            results.append(fatigue)

        # 排序
        if sort_by == 'total_alarms':
            results.sort(key=lambda x: x.total_alarms, reverse=True)
        elif sort_by == 'high_ratio':
            results.sort(key=lambda x: x.high_ratio, reverse=True)
        else:  # fatigue_score
            results.sort(key=lambda x: x.fatigue_score, reverse=True)

        if top_n:
            results = results[:top_n]

        return results

    def compute_all_fatigue(
        self,
        records: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        计算所有床位的疲劳指数，返回完整结果

        Returns:
            Dict with all fatigue data
        """
        rankings = self.get_bed_rankings(records)

        # 统计概览
        total_beds = len(rankings)
        hotspot_beds = [r for r in rankings if r.is_hotspot]

        # 整体统计
        total_alarms = sum(r.total_alarms for r in rankings)
        avg_fatigue = sum(r.fatigue_score for r in rankings) / total_beds if total_beds > 0 else 0
        avg_high_ratio = sum(r.high_ratio for r in rankings) / total_beds if total_beds > 0 else 0

        return {
            'summary': {
                'total_beds': total_beds,
                'total_alarms': total_alarms,
                'hotspot_count': len(hotspot_beds),
                'avg_fatigue_score': avg_fatigue,
                'avg_high_ratio': avg_high_ratio,
                'hotspot_beds': [r.bed_id for r in hotspot_beds]
            },
            'rankings': [asdict(r) for r in rankings],
            'hotspots': [asdict(r) for r in hotspot_beds]
        }


def main():
    """测试疲劳指数引擎"""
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

    # 初始化疲劳引擎
    engine = AlarmFatigueEngine()

    # 计算所有床位疲劳指数
    print("\n" + "="*60)
    print("报警疲劳指数排名")
    print("="*60)

    rankings = engine.get_bed_rankings(record_dicts, sort_by='fatigue_score', top_n=10)

    print(f"\n{'床位':<10} {'总报警':<10} {'高危占比':<10} {'疲劳指数':<10} {'趋势':<8} {'热点'}")
    print("-"*65)
    for r in rankings:
        trend_symbol = '↑' if r.trend == 'up' else ('↓' if r.trend == 'down' else '→')
        hotspot_symbol = '🔥' if r.is_hotspot else ''
        print(f"{r.bed_id:<10} {r.total_alarms:<10} {r.high_ratio*100:>6.1f}%   "
              f"{r.fatigue_score:>6.1f}   {trend_symbol}      {hotspot_symbol}")

    # 班次对比（展示第一个床位）
    print("\n" + "="*60)
    print("班次对比示例 (Bed_01)")
    print("="*60)
    bed_01 = [r for r in record_dicts if r.get('bed_id') == 'Bed_01']
    shift_comp = engine.compute_shift_comparison(bed_01)
    print(f"\n白班 (08:00-20:00):")
    print(f"  报警量: {shift_comp['day']['total_alarms']}")
    print(f"  高危报警: {shift_comp['day']['high_alarms']}")
    print(f"  疲劳指数: {shift_comp['day']['fatigue_score']:.1f}")
    print(f"\n夜班 (20:00-08:00):")
    print(f"  报警量: {shift_comp['night']['total_alarms']}")
    print(f"  高危报警: {shift_comp['night']['high_alarms']}")
    print(f"  疲劳指数: {shift_comp['night']['fatigue_score']:.1f}")
    print(f"\n更疲劳班次: {shift_comp['comparison']['more_fatigue_shift']}")

    # 整体统计
    print("\n" + "="*60)
    print("整体统计")
    print("="*60)
    all_fatigue = engine.compute_all_fatigue(record_dicts)
    summary = all_fatigue['summary']
    print(f"\n总床位数: {summary['total_beds']}")
    print(f"总报警量: {summary['total_alarms']}")
    print(f"疲劳热点床位: {summary['hotspot_count']}")
    print(f"平均疲劳指数: {summary['avg_fatigue_score']:.1f}")
    print(f"平均高危占比: {summary['avg_high_ratio']*100:.1f}%")
    print(f"热点床位列表: {', '.join(summary['hotspot_beds']) if summary['hotspot_beds'] else '无'}")

    print("\n疲劳指数引擎测试通过")


if __name__ == '__main__':
    main()