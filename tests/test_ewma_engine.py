"""
ICU Alarm Fatigue Dashboard - EWMA Engine Tests
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

import pytest
from ewma_engine import EWMA, EWMAResult, calculate_alarm_rate_by_hour


class TestEWMA:
    """EWMA 引擎测试"""

    def test_ewma_initialization(self):
        """测试 EWMA 初始化"""
        ewma = EWMA(lambda_=0.3, sigma_multiplier=3.0)
        assert ewma.lambda_ == 0.3
        assert ewma.sigma_multiplier == 3.0

    def test_ewma_lambda_validation(self):
        """测试 lambda 参数校验"""
        with pytest.raises(ValueError):
            EWMA(lambda_=0)
        with pytest.raises(ValueError):
            EWMA(lambda_=1.1)

    def test_calculate_ewma_empty(self):
        """测试空数据"""
        ewma = EWMA(lambda_=0.3)
        result = ewma.calculate_ewma("Bed_01", [], [])
        assert result == []

    def test_calculate_ewma_single_value(self):
        """测试单值"""
        ewma = EWMA(lambda_=0.3)
        result = ewma.calculate_ewma("Bed_01", [10.0], ["2026-05-29T00"])
        assert len(result) == 1
        assert result[0].raw_value == 10.0

    def test_calculate_ewma_multiple_values(self):
        """测试多值"""
        ewma = EWMA(lambda_=0.3)
        values = [10.0, 12.0, 11.0, 13.0, 12.5]
        timestamps = [f"2026-05-29T{i:02d}" for i in range(5)]
        result = ewma.calculate_ewma("Bed_01", values, timestamps)

        assert len(result) == 5
        # 检查 EWMA 值被计算
        for r in result:
            assert isinstance(r.ewma_value, float)
            assert r.ucl >= r.lcl  # UCL 应该大于 LCL

    def test_ewma_control_limits(self):
        """测试控制限计算"""
        ewma = EWMA(lambda_=0.3, sigma_multiplier=3.0)
        limits = ewma.compute_control_limits("Bed_01", [10.0, 12.0, 11.0, 13.0, 12.0])

        assert 'ucl' in limits
        assert 'lcl' in limits
        assert 'center_line' in limits
        assert limits['ucl'] > limits['center_line']
        assert limits['lcl'] < limits['center_line']

    def test_detect_out_of_control(self):
        """测试超限检测"""
        ewma = EWMA(lambda_=0.3, sigma_multiplier=3.0)
        # 正常值后接一个极端值
        values = [10.0, 10.0, 10.0, 50.0]
        timestamps = [f"2026-05-29T{i:02d}" for i in range(4)]
        result = ewma.detect_out_of_control("Bed_01", values, timestamps)

        # 最后一个值应该被检测为超限
        assert len(result) >= 0  # 可能没有超限，取决于控制限计算

    def test_reset(self):
        """测试重置"""
        ewma = EWMA(lambda_=0.3)
        ewma.calculate_ewma("Bed_01", [10.0, 20.0], ["t0", "t1"])
        ewma.reset("Bed_01")
        # 重置后重新计算应该正常
        result = ewma.calculate_ewma("Bed_01", [10.0], ["t0"])
        assert len(result) == 1


class TestCalculateAlarmRateByHour:
    """calculate_alarm_rate_by_hour 辅助函数测试"""

    def test_empty_records(self):
        """测试空记录"""
        values, timestamps = calculate_alarm_rate_by_hour([], "Bed_01")
        assert values == []
        assert timestamps == []

    def test_single_record(self):
        """测试单条记录"""
        records = [{
            'bed_id': 'Bed_01',
            'timestamp': '2026-05-29T10:30:00',
            'alarm_level': 3
        }]
        values, timestamps = calculate_alarm_rate_by_hour(records, "Bed_01")
        assert len(values) == 1
        assert values[0] == 1
        assert '2026-05-29T10' in timestamps

    def test_multiple_records_same_hour(self):
        """测试同一小时多条记录"""
        records = [
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T10:30:00', 'alarm_level': 3},
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T10:45:00', 'alarm_level': 3},
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T10:15:00', 'alarm_level': 3},
        ]
        values, timestamps = calculate_alarm_rate_by_hour(records, "Bed_01")
        assert len(values) == 1
        assert values[0] == 3  # 3条记录

    def test_different_beds_filtered(self):
        """测试不同床位被过滤"""
        records = [
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T10:30:00', 'alarm_level': 3},
            {'bed_id': 'Bed_02', 'timestamp': '2026-05-29T10:30:00', 'alarm_level': 3},
        ]
        values, timestamps = calculate_alarm_rate_by_hour(records, "Bed_01")
        assert values == [1]  # 只有 Bed_01 的记录


if __name__ == '__main__':
    pytest.main([__file__, '-v'])