"""
ICU Alarm Fatigue Dashboard - Data Loader Module
数据适配层：CSV 读取、字段解析、数据验证
"""

import csv
import os
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional, Dict, Any


@dataclass
class AlarmRecord:
    """单条报警记录"""
    bed_id: str
    timestamp: datetime
    alarm_level: int  # 1-5
    alarm_type: str
    device_id: str
    nurse_id: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            'bed_id': self.bed_id,
            'timestamp': self.timestamp.isoformat(),
            'alarm_level': self.alarm_level,
            'alarm_type': self.alarm_type,
            'device_id': self.device_id,
            'nurse_id': self.nurse_id
        }


class DataLoader:
    """数据加载器：读取 ICU 报警 CSV 并验证"""

    def __init__(self, csv_path: str):
        self.csv_path = csv_path
        self.records: List[AlarmRecord] = []
        self.errors: List[str] = []

    def load_csv(self) -> List[AlarmRecord]:
        """读取并解析 CSV 文件"""
        if not os.path.exists(self.csv_path):
            raise FileNotFoundError(f"CSV 文件不存在: {self.csv_path}")

        records = []
        with open(self.csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    record = self._parse_row(row)
                    if record:
                        records.append(record)
                except ValueError as e:
                    self.errors.append(f"解析行失败: {row}, 错误: {e}")

        self.records = records
        return records

    def _parse_row(self, row: Dict[str, str]) -> Optional[AlarmRecord]:
        """解析单行数据"""
        # 检查必填字段
        required_fields = ['bed_id', 'timestamp', 'alarm_level', 'alarm_type', 'device_id', 'nurse_id']
        for field in required_fields:
            if field not in row or not row[field]:
                raise ValueError(f"缺少必填字段: {field}")

        # 解析时间戳
        timestamp = self.parse_timestamp(row['timestamp'])

        # 解析报警级别 (1-5)
        alarm_level = int(row['alarm_level'])
        if alarm_level < 1 or alarm_level > 5:
            raise ValueError(f"报警级别超出范围 (1-5): {alarm_level}")

        return AlarmRecord(
            bed_id=row['bed_id'],
            timestamp=timestamp,
            alarm_level=alarm_level,
            alarm_type=row['alarm_type'],
            device_id=row['device_id'],
            nurse_id=row['nurse_id']
        )

    @staticmethod
    def parse_timestamp(ts_str: str) -> datetime:
        """解析 ISO 8601 格式时间戳"""
        # 支持格式: 2026-05-27T12:27:17
        if 'T' in ts_str:
            return datetime.fromisoformat(ts_str.replace('Z', ''))
        # 备用格式
        return datetime.strptime(ts_str, '%Y-%m-%d %H:%M:%S')

    def validate_records(self) -> bool:
        """验证数据完整性"""
        if not self.records:
            return False

        for record in self.records:
            if not record.bed_id:
                self.errors.append("发现空 bed_id")
                return False
            if record.alarm_level < 1 or record.alarm_level > 5:
                self.errors.append(f"无效报警级别: {record.alarm_level}")
                return False

        return True

    def get_beds(self) -> List[str]:
        """获取所有床位 ID"""
        return list(set(r.bed_id for r in self.records))

    def get_alarm_types(self) -> List[str]:
        """获取所有报警类型"""
        return list(set(r.alarm_type for r in self.records))

    def filter_by_bed(self, bed_id: str) -> List[AlarmRecord]:
        """按床位过滤"""
        return [r for r in self.records if r.bed_id == bed_id]

    def filter_by_level(self, min_level: int = 0) -> List[AlarmRecord]:
        """按报警级别过滤（>= min_level）"""
        return [r for r in self.records if r.alarm_level >= min_level]

    def get_time_range(self) -> tuple:
        """获取数据时间范围"""
        if not self.records:
            return None, None
        timestamps = [r.timestamp for r in self.records]
        return min(timestamps), max(timestamps)


def main():
    """测试数据加载器"""
    import sys
    if len(sys.argv) > 1:
        csv_path = sys.argv[1]
    else:
        csv_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'icu_alarms_sample.csv')

    print(f"读取数据: {csv_path}")
    loader = DataLoader(csv_path)
    records = loader.load_csv()

    print(f"加载记录数: {len(records)}")
    print(f"床位列表: {loader.get_beds()}")
    print(f"报警类型: {loader.get_alarm_types()}")

    start_time, end_time = loader.get_time_range()
    print(f"时间范围: {start_time} ~ {end_time}")

    if loader.errors:
        print(f"解析错误: {len(loader.errors)}")
        for err in loader.errors[:5]:
            print(f"  - {err}")

    # 测试验证
    print(f"\n数据验证: {'通过' if loader.validate_records() else '失败'}")


if __name__ == '__main__':
    main()