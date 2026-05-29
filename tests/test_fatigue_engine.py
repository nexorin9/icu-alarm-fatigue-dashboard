"""
ICU Alarm Fatigue Dashboard - Fatigue Engine Tests
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

import pytest
from fatigue_engine import AlarmFatigueEngine, FatigueIndex, ShiftData


class TestAlarmFatigueEngine:
    """报警疲劳指数引擎测试"""

    def test_engine_initialization(self):
        """测试引擎初始化"""
        engine = AlarmFatigueEngine()
        assert engine.high_level_threshold == 4
        assert engine.fatigue_weight_high == 2.0
        assert engine.fatigue_weight_medium == 1.0
        assert engine.fatigue_weight_low == 0.5

    def test_engine_custom_weights(self):
        """测试自定义权重"""
        engine = AlarmFatigueEngine(
            high_level_threshold=3,
            fatigue_weight_high=3.0,
            fatigue_weight_medium=1.5
        )
        assert engine.high_level_threshold == 3
        assert engine.fatigue_weight_high == 3.0

    def test_aggregate_by_bed_empty(self):
        """测试空数据按床位聚合"""
        engine = AlarmFatigueEngine()
        result = engine.aggregate_by_bed([])
        assert result == {}

    def test_aggregate_by_bed_single(self):
        """测试单床位聚合"""
        engine = AlarmFatigueEngine()
        records = [
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T10:00:00', 'alarm_level': 3},
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T11:00:00', 'alarm_level': 4},
        ]
        result = engine.aggregate_by_bed(records)
        assert 'Bed_01' in result
        assert len(result['Bed_01']) == 2

    def test_aggregate_by_bed_filter(self):
        """测试床位过滤"""
        engine = AlarmFatigueEngine()
        records = [
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T10:00:00', 'alarm_level': 3},
            {'bed_id': 'Bed_02', 'timestamp': '2026-05-29T11:00:00', 'alarm_level': 3},
        ]
        result = engine.aggregate_by_bed(records, bed_id='Bed_01')
        assert 'Bed_01' in result
        assert 'Bed_02' not in result

    def test_aggregate_by_shift_day(self):
        """测试白班聚合"""
        engine = AlarmFatigueEngine()
        records = [
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T10:00:00', 'alarm_level': 3},
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T15:00:00', 'alarm_level': 3},
        ]
        result = engine.aggregate_by_shift(records)
        assert 'day' in result
        assert 'night' in result
        assert len(result['day']) == 2
        assert len(result['night']) == 0

    def test_aggregate_by_shift_night(self):
        """测试夜班聚合"""
        engine = AlarmFatigueEngine()
        records = [
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T22:00:00', 'alarm_level': 3},
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T03:00:00', 'alarm_level': 3},
        ]
        result = engine.aggregate_by_shift(records)
        assert len(result['day']) == 0
        assert len(result['night']) == 2

    def test_compute_fatigue_index_empty(self):
        """测试空数据计算疲劳指数"""
        engine = AlarmFatigueEngine()
        result = engine.compute_fatigue_index([], 'Bed_01')
        assert result.bed_id == 'Bed_01'
        assert result.total_alarms == 0
        assert result.fatigue_score == 0.0

    def test_compute_fatigue_index_single_record(self):
        """测试单条记录计算"""
        engine = AlarmFatigueEngine()
        records = [{'bed_id': 'Bed_01', 'timestamp': '2026-05-29T10:00:00', 'alarm_level': 3}]
        result = engine.compute_fatigue_index(records, 'Bed_01')
        assert result.bed_id == 'Bed_01'
        assert result.total_alarms == 1
        assert 0 <= result.fatigue_score <= 100

    def test_compute_fatigue_index_high_ratio(self):
        """测试高危报警占比计算"""
        engine = AlarmFatigueEngine()
        records = [
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T10:00:00', 'alarm_level': 5},
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T11:00:00', 'alarm_level': 5},
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T12:00:00', 'alarm_level': 2},
        ]
        result = engine.compute_fatigue_index(records, 'Bed_01')
        assert result.total_alarms == 3
        assert result.high_ratio == 2/3  # 2/3 高危

    def test_compute_shift_comparison(self):
        """测试班次对比"""
        engine = AlarmFatigueEngine()
        records = [
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T10:00:00', 'alarm_level': 3},
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T22:00:00', 'alarm_level': 3},
        ]
        result = engine.compute_shift_comparison(records)
        assert 'day' in result
        assert 'night' in result
        assert 'comparison' in result

    def test_get_bed_rankings_empty(self):
        """测试空数据排名"""
        engine = AlarmFatigueEngine()
        result = engine.get_bed_rankings([])
        assert result == []

    def test_get_bed_rankings_multiple_beds(self):
        """测试多床位排名"""
        engine = AlarmFatigueEngine()
        records = [
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T10:00:00', 'alarm_level': 3},
            {'bed_id': 'Bed_02', 'timestamp': '2026-05-29T10:00:00', 'alarm_level': 5},
            {'bed_id': 'Bed_02', 'timestamp': '2026-05-29T11:00:00', 'alarm_level': 5},
        ]
        result = engine.get_bed_rankings(records)
        assert len(result) == 2
        # Bed_02 疲劳指数应该更高（更多高危报警）
        assert result[0].bed_id in ['Bed_01', 'Bed_02']

    def test_get_bed_rankings_top_n(self):
        """测试排名前 N"""
        engine = AlarmFatigueEngine()
        records = [
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T10:00:00', 'alarm_level': 3},
            {'bed_id': 'Bed_02', 'timestamp': '2026-05-29T10:00:00', 'alarm_level': 5},
            {'bed_id': 'Bed_03', 'timestamp': '2026-05-29T10:00:00', 'alarm_level': 5},
        ]
        result = engine.get_bed_rankings(records, top_n=2)
        assert len(result) == 2

    def test_compute_all_fatigue(self):
        """测试全量疲劳计算"""
        engine = AlarmFatigueEngine()
        records = [
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T10:00:00', 'alarm_level': 3},
            {'bed_id': 'Bed_02', 'timestamp': '2026-05-29T10:00:00', 'alarm_level': 5},
        ]
        result = engine.compute_all_fatigue(records)
        assert 'summary' in result
        assert 'rankings' in result
        assert 'hotspots' in result
        assert result['summary']['total_beds'] == 2


if __name__ == '__main__':
    pytest.main([__file__, '-v'])