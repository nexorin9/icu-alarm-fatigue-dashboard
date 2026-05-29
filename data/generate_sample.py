#!/usr/bin/env python3
"""生成模拟 ICU 监护报警 CSV 数据"""
import csv
import random
from datetime import datetime, timedelta

# 报警类型及其典型级别
ALARM_TYPES = {
    'SpO2_low': [2, 3, 4, 5],
    'HR_high': [3, 4, 5],
    'HR_low': [2, 3, 4],
    'BP_sys_high': [3, 4],
    'BP_sys_low': [3, 4, 5],
    'BP_dia_high': [2, 3],
    'BP_dia_low': [3, 4],
    'Temp_high': [3, 4],
    'Temp_low': [2, 3],
    'RESP_high': [2, 3],
    'RESP_low': [3, 4, 5],
    'CVP_high': [2, 3],
    'CVP_low': [2, 3],
    'ABP_art_high': [2, 3],
    'ABP_art_low': [3, 4],
}

BEDS = [f'Bed_{i:02d}' for i in range(1, 13)]  # Bed_01 - Bed_12
NURSES = [f'N{i:03d}' for i in range(1, 9)]    # N001 - N008
DEVICES = [f'DEV_{i:04d}' for i in range(1, 25)]  # DEV_0001 - DEV_0024

def generate_timestamp(base_date, day_offset, hour, minute):
    return (base_date + timedelta(days=day_offset, hours=hour, minutes=minute)).isoformat()

def generate_records():
    """生成 2000+ 条模拟报警记录，覆盖 7 天"""
    records = []
    base_date = datetime(2026, 5, 22, 0, 0, 0)  # 从 5月22日开始

    # 每个床位每天约生成 24-30 条记录，12床位*7天*25条 ≈ 2100 条
    for day in range(7):
        for bed in BEDS:
            # 白班 (8-20点) 报警更频繁
            for hour in range(24):
                # 根据时间生成不同数量的报警
                if 8 <= hour < 20:
                    count = random.randint(3, 8)  # 白班多报警
                else:
                    count = random.randint(1, 4)  # 夜班少报警

                for _ in range(count):
                    alarm_type = random.choice(list(ALARM_TYPES.keys()))
                    alarm_levels = ALARM_TYPES[alarm_type]
                    alarm_level = random.choice(alarm_levels)
                    device = random.choice(DEVICES)
                    nurse = random.choice(NURSES)
                    minute = random.randint(0, 59)
                    second = random.randint(0, 59)

                    timestamp = generate_timestamp(base_date, day, hour, minute).replace(
                        '2026-05-22', f'2026-05-{22+day}')
                    # 修正日期部分
                    ts_obj = base_date + timedelta(days=day, hours=hour, minutes=minute, seconds=second)
                    timestamp = ts_obj.isoformat()

                    records.append({
                        'bed_id': bed,
                        'timestamp': timestamp,
                        'alarm_level': alarm_level,
                        'alarm_type': alarm_type,
                        'device_id': device,
                        'nurse_id': nurse
                    })

    # 打乱顺序
    random.shuffle(records)
    return records

def write_csv(filename, records):
    fieldnames = ['bed_id', 'timestamp', 'alarm_level', 'alarm_type', 'device_id', 'nurse_id']
    with open(filename, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)
    return len(records)

if __name__ == '__main__':
    records = generate_records()
    count = write_csv('icu_alarms_sample.csv', records)
    print(f"已生成 {count} 条报警记录")