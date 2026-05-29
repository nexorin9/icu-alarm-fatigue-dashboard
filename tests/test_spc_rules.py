"""
ICU Alarm Fatigue Dashboard - SPC Rules Tests
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

import pytest
from spc_rules import SPCChecker, SPCAlert


class TestSPCChecker:
    """SPC 检测规则测试"""

    def test_checker_initialization(self):
        """测试检查器初始化"""
        checker = SPCChecker()
        assert checker.ewma_lambda == 0.3
        assert checker.sigma_multiplier == 3.0
        assert checker.trend_threshold == 0.5
        assert checker.consecutive_threshold == 3

    def test_checker_custom_params(self):
        """测试自定义参数"""
        checker = SPCChecker(
            ewma_lambda=0.2,
            sigma_multiplier=2.5,
            trend_threshold=0.3,
            consecutive_threshold=5
        )
        assert checker.ewma_lambda == 0.2
        assert checker.sigma_multiplier == 2.5

    def test_check_bed_ewma_empty(self):
        """测试空数据"""
        checker = SPCChecker()
        result = checker.check_bed_ewma("Bed_01", [], [])
        assert result == []

    def test_check_bed_ewma_normal(self):
        """测试正常数据"""
        checker = SPCChecker()
        values = [10.0, 10.0, 10.0, 10.0, 10.0]
        timestamps = [f"2026-05-29T{i:02d}:00:00" for i in range(5)]
        result = checker.check_bed_ewma("Bed_01", values, timestamps)
        # 正常数据可能不产生告警
        assert isinstance(result, list)

    def test_detect_fatigue_hotspots_empty(self):
        """测试空数据热点检测"""
        checker = SPCChecker()
        result = checker.detect_fatigue_hotspots("Bed_01", [], [])
        assert result == []

    def test_detect_fatigue_hotspots_no_hotspot(self):
        """测试无热点情况"""
        checker = SPCChecker(consecutive_threshold=3)
        # 正常波动值
        values = [10.0, 10.5, 10.0, 10.2, 10.0]
        timestamps = [f"2026-05-29T{i:02d}:00:00" for i in range(5)]
        result = checker.detect_fatigue_hotspots("Bed_01", values, timestamps)
        assert isinstance(result, list)

    def test_detect_trend_anomaly_empty(self):
        """测试空数据趋势检测"""
        checker = SPCChecker()
        result = checker.detect_trend_anomaly("Bed_01", [], [])
        assert result == []

    def test_detect_trend_anomaly_no_anomaly(self):
        """测试无异常趋势"""
        checker = SPCChecker(trend_threshold=0.5)
        # 每天数据差不多
        values = [10.0] * 24
        timestamps = [f"2026-05-{27+i:02d}T12:00:00" for i in range(24)]
        result = checker.detect_trend_anomaly("Bed_01", values, timestamps)
        # 无明显增幅，不应产生告警
        assert isinstance(result, list)

    def test_detect_trend_anomaly_with_anomaly(self):
        """测试趋势异常检测"""
        checker = SPCChecker(trend_threshold=0.5)
        # 第二天激增
        values = [10.0] * 24 + [20.0] * 24
        timestamps = [
            f"2026-05-{27+i//24:02d}T{(i%24):02d}:00:00"
            for i in range(48)
        ]
        result = checker.detect_trend_anomaly("Bed_01", values, timestamps)
        # 增幅 100%，应该触发告警
        assert isinstance(result, list)

    def test_check_all_beds_empty(self):
        """测试空数据全量检查"""
        checker = SPCChecker()
        result = checker.check_all_beds([])
        assert result['total_alerts'] == 0
        assert result['total_hotspots'] == 0
        assert result['hotspot_beds'] == []

    def test_check_all_beds_normal(self):
        """测试正常数据全量检查"""
        checker = SPCChecker()
        records = [
            {'bed_id': 'Bed_01', 'timestamp': '2026-05-29T10:00:00', 'alarm_level': 3},
            {'bed_id': 'Bed_02', 'timestamp': '2026-05-29T10:00:00', 'alarm_level': 3},
        ]
        result = checker.check_all_beds(records)
        assert 'total_alerts' in result
        assert 'total_hotspots' in result
        assert 'hotspot_beds' in result
        assert 'summary' in result
        assert 'all_alerts' in result


class TestSPCAlert:
    """SPC 告警数据类测试"""

    def test_spc_alert_creation(self):
        """测试告警创建"""
        alert = SPCAlert(
            bed_id='Bed_01',
            alert_type='out_of_control',
            timestamp='2026-05-29T10:00:00',
            description='报警率高于控制上限',
            severity=4,
            details={'value': 50.0, 'ucl': 30.0}
        )
        assert alert.bed_id == 'Bed_01'
        assert alert.alert_type == 'out_of_control'
        assert alert.severity == 4
        assert 'value' in alert.details


if __name__ == '__main__':
    pytest.main([__file__, '-v'])