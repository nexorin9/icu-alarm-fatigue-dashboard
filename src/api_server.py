"""
ICU Alarm Fatigue Dashboard - Python FastAPI Web API Server
提供 /analyze、/fatigue/{bed_id}、/heatmap、/shifts、/alarm-types 等端点
直接返回 JSON 给 Node.js Web 层调用（实现双层解耦）
"""

import os
import sys
from typing import Optional, List, Dict, Any
from datetime import datetime

# 添加 src 目录到 path
sys.path.insert(0, os.path.dirname(__file__))

from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from data_loader import DataLoader
from fatigue_engine import AlarmFatigueEngine
from ewma_engine import EWMA
from spc_rules import SPCChecker


# 初始化 FastAPI 应用
app = FastAPI(
    title="ICU Alarm Fatigue API",
    description="ICU 报警疲劳分析 Web API 服务",
    version="1.0.0"
)

# 添加 CORS 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 全局变量
DATA_DIR = os.path.join(os.path.dirname(__file__), '..', 'data')
DEFAULT_CSV = os.path.join(DATA_DIR, 'icu_alarms_sample.csv')


class AnalyzeRequest(BaseModel):
    """分析请求"""
    csv_path: Optional[str] = None
    bed_id: Optional[str] = None


class AlarmDetailResponse(BaseModel):
    """报警详情响应"""
    bed_id: str
    hour: int
    total_alarms: int
    high_alarms: int
    alarms: List[Dict[str, Any]]


def load_analysis_data(csv_path: Optional[str] = None) -> tuple:
    """
    加载分析数据

    Returns:
        (records, loader, engine)
    """
    path = csv_path or DEFAULT_CSV
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail=f"数据文件不存在: {path}")

    loader = DataLoader(path)
    records = loader.load_csv()
    record_dicts = [r.to_dict() for r in records]

    engine = AlarmFatigueEngine()

    return record_dicts, loader, engine


@app.get("/")
async def root():
    """API 根路径"""
    return {
        "service": "ICU Alarm Fatigue API",
        "version": "1.0.0",
        "status": "running"
    }


@app.get("/health")
async def health():
    """健康检查"""
    return {"status": "ok", "timestamp": datetime.now().isoformat()}


@app.post("/analyze")
async def analyze(request: AnalyzeRequest):
    """
    全局分析接口：返回所有床位疲劳指数

    Body:
        csv_path: 可选，CSV 文件路径
        bed_id: 可选，指定床位
    """
    record_dicts, loader, engine = load_analysis_data(request.csv_path)

    if request.bed_id:
        # 单床位分析
        bed_records = [r for r in record_dicts if r.get('bed_id') == request.bed_id]
        if not bed_records:
            raise HTTPException(status_code=404, detail=f"床位 {request.bed_id} 无数据")

        fatigue = engine.compute_fatigue_index(bed_records, request.bed_id)
        shift_comp = engine.compute_shift_comparison(bed_records)

        return {
            "bed_id": request.bed_id,
            "fatigue_index": fatigue.fatigue_score,
            "total_alarms": fatigue.total_alarms,
            "high_alarm_ratio": fatigue.high_ratio,
            "trend": fatigue.trend,
            "is_hotspot": fatigue.is_hotspot,
            "shift_comparison": shift_comp
        }
    else:
        # 全局分析
        all_fatigue = engine.compute_all_fatigue(record_dicts)

        # 计算 EWMA
        bed_hourly = _compute_bed_hourly_counts(record_dicts)
        ewma_monitor = EWMA(lambda_=0.2)
        ewma_results = {}
        for bed_id, hourly_data in bed_hourly.items():
            sorted_days = sorted(hourly_data.keys())
            ewma_values = []
            for day in sorted_days:
                day_values = hourly_data[day]
                total = sum(day_values.values())
                ewma_values.append(total)
            result = ewma_monitor.calculate_ewma(bed_id, ewma_values, sorted_days)
            ewma_results[bed_id] = result

        # 合并结果
        for ranking in all_fatigue['rankings']:
            bed_id = ranking['bed_id']
            if bed_id in ewma_results and ewma_results[bed_id]:
                # EWMA 结果已通过 fatigue_engine.is_hotspot 合并，此处仅添加 ewma_value
                ranking['ewma_value'] = ewma_results[bed_id][-1].ewma_value if ewma_results[bed_id] else 0
                # 同时更新 is_hotspot（基于 EWMA 超限）
                last_ewma = ewma_results[bed_id][-1]
                if last_ewma.is_out_of_control:
                    ranking['is_hotspot'] = True

        return all_fatigue


@app.get("/fatigue/{bed_id}")
async def get_fatigue(bed_id: str, csv_path: Optional[str] = None):
    """
    获取床位疲劳指数详情

    Path:
        bed_id: 床位 ID
    Query:
        csv_path: 可选，CSV 文件路径
    """
    record_dicts, loader, engine = load_analysis_data(csv_path)

    bed_records = [r for r in record_dicts if r.get('bed_id') == bed_id]
    if not bed_records:
        raise HTTPException(status_code=404, detail=f"床位 {bed_id} 无数据")

    # 计算疲劳指数
    fatigue = engine.compute_fatigue_index(bed_records, bed_id)

    # 计算 EWMA
    bed_hourly = _compute_bed_hourly_counts(record_dicts)
    ewma_monitor = EWMA(lambda_=0.2)
    ewma_out_of_control = False

    if bed_id in bed_hourly:
        hourly_data = bed_hourly[bed_id]
        sorted_days = sorted(hourly_data.keys())
        ewma_values = []
        for day in sorted_days:
            day_values = hourly_data[day]
            total = sum(day_values.values())
            ewma_values.append(total)
        result = ewma_monitor.calculate_ewma(bed_id, ewma_values, sorted_days)
        if result and len(result) > 0:
            ewma_out_of_control = result[0].is_out_of_control

    # 班次对比
    shift_comp = engine.compute_shift_comparison(bed_records)

    # 计算趋势数据
    trend_data = []
    for day in sorted_days:
        day_values = hourly_data[day]
        total = sum(day_values.values())
        trend_data.append({
            "date": day,
            "alarm_count": total
        })

    return {
        "bed_id": bed_id,
        "fatigue_index": fatigue.fatigue_score,
        "total_alarms": fatigue.total_alarms,
        "high_alarm_ratio": fatigue.high_ratio,
        "effective_alarm_rate": fatigue.effective_alarm_rate,
        "trend": fatigue.trend,
        "trend_percentage": fatigue.trend_percentage,
        "is_hotspot": fatigue.is_hotspot,
        "ewma_out_of_control": ewma_out_of_control,
        "shift_comparison": shift_comp,
        "trend_data": trend_data
    }


@app.get("/heatmap")
async def get_heatmap(csv_path: Optional[str] = None):
    """
    获取热力图数据

    Query:
        csv_path: 可选，CSV 文件路径
    """
    record_dicts, loader, engine = load_analysis_data(csv_path)

    # 计算 bed x hour 矩阵
    bed_hourly = _compute_bed_hourly_counts(record_dicts)

    beds = sorted(bed_hourly.keys())
    hours = list(range(24))

    # 构建 24 小时矩阵
    matrix = []
    for bed_id in beds:
        hour_counts = [0] * 24
        for day, day_data in bed_hourly.get(bed_id, {}).items():
            for hour, count in day_data.items():
                if 0 <= hour < 24:
                    hour_counts[hour] += count
        matrix.append(hour_counts)

    # 找出最大值
    max_count = 0
    for row in matrix:
        for count in row:
            if count > max_count:
                max_count = count

    return {
        "beds": beds,
        "hours": hours,
        "data": matrix,
        "max_count": max_count,
        "summary": {
            "total_beds": len(beds),
            "total_hours": 24
        }
    }


@app.get("/shifts/{bed_id}")
async def get_shifts(bed_id: str, csv_path: Optional[str] = None):
    """
    获取床位白班/夜班对比数据

    Path:
        bed_id: 床位 ID
    Query:
        csv_path: 可选，CSV 文件路径
    """
    record_dicts, loader, engine = load_analysis_data(csv_path)

    bed_records = [r for r in record_dicts if r.get('bed_id') == bed_id]
    if not bed_records:
        raise HTTPException(status_code=404, detail=f"床位 {bed_id} 无数据")

    shift_comp = engine.compute_shift_comparison(bed_records)

    # 添加每日明细
    daily = _compute_shift_daily(bed_records)

    return {
        "bed_id": bed_id,
        "day": shift_comp["day"],
        "night": shift_comp["night"],
        "comparison": shift_comp["comparison"],
        "daily": daily
    }


@app.get("/alarm-types")
async def get_alarm_types(
    bed_id: Optional[str] = None,
    csv_path: Optional[str] = None
):
    """
    获取报警类型分布

    Query:
        bed_id: 可选，床位 ID
        csv_path: 可选，CSV 文件路径
    """
    record_dicts, loader, engine = load_analysis_data(csv_path)

    if bed_id:
        bed_records = [r for r in record_dicts if r.get('bed_id') == bed_id]
    else:
        bed_records = record_dicts

    # 统计各类型
    type_counts: Dict[str, Dict[str, int]] = {}
    for record in bed_records:
        alarm_type = record.get('alarm_type', 'Unknown')
        if alarm_type not in type_counts:
            type_counts[alarm_type] = {'total': 0, 'high': 0}

        type_counts[alarm_type]['total'] += 1
        if record.get('alarm_level', 0) >= 4:
            type_counts[alarm_type]['high'] += 1

    # 转换为列表并排序
    result = []
    for alarm_type, counts in type_counts.items():
        total = counts['total']
        high = counts['high']
        result.append({
            "type": alarm_type,
            "total": total,
            "high": high,
            "ratio": high / total if total > 0 else 0
        })

    result.sort(key=lambda x: x['total'], reverse=True)

    return {
        "bed_id": bed_id or "all",
        "types": result,
        "total_alarms": sum(t['total'] for t in result)
    }


@app.get("/alarm-detail")
async def get_alarm_detail(
    bed_id: str,
    hour: int = Query(..., ge=0, le=23),
    csv_path: Optional[str] = None
):
    """
    获取指定床位和小时的报警详情

    Path:
        bed_id: 床位 ID
    Query:
        hour: 小时 (0-23)
        csv_path: 可选，CSV 文件路径
    """
    record_dicts, loader, engine = load_analysis_data(csv_path)

    bed_records = [r for r in record_dicts if r.get('bed_id') == bed_id]

    # 过滤该小时的数据
    hour_records = []
    for record in bed_records:
        ts = record.get('timestamp', '')
        if ts:
            record_hour = int(ts[11:13]) if len(ts) >= 13 else 0
            if record_hour == hour:
                hour_records.append(record)

    high_alarms = [r for r in hour_records if r.get('alarm_level', 0) >= 4]

    return {
        "bed_id": bed_id,
        "hour": hour,
        "total_alarms": len(hour_records),
        "high_alarms": len(high_alarms),
        "alarms": hour_records
    }


def _compute_bed_hourly_counts(records: List[Dict[str, Any]]) -> Dict[str, Dict[str, Dict[int, int]]]:
    """
    计算每个床位每天每小时的报警数

    Returns:
        {
            'Bed_01': {
                '2026-05-22': {0: 5, 1: 3, ...},
                ...
            },
            ...
        }
    """
    bed_hourly: Dict[str, Dict[str, Dict[int, int]]] = {}

    for record in records:
        bed_id = record.get('bed_id')
        ts = record.get('timestamp', '')

        if not bed_id or not ts:
            continue

        # 解析日期和小时
        date = ts[:10]  # YYYY-MM-DD
        hour = int(ts[11:13]) if len(ts) >= 13 else 0

        if bed_id not in bed_hourly:
            bed_hourly[bed_id] = {}
        if date not in bed_hourly[bed_id]:
            bed_hourly[bed_id][date] = {h: 0 for h in range(24)}

        bed_hourly[bed_id][date][hour] += 1

    return bed_hourly


def _compute_shift_daily(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    计算每日白班/夜班明细

    Returns:
        [
            {"date": "2026-05-22", "day_alarms": 100, "night_alarms": 50, ...},
            ...
        ]
    """
    daily_data: Dict[str, Dict[str, int]] = {}

    for record in records:
        ts = record.get('timestamp', '')
        if not ts:
            continue

        date = ts[:10]
        hour = int(ts[11:13]) if len(ts) >= 13 else 0

        if date not in daily_data:
            daily_data[date] = {'day': 0, 'night': 0, 'day_high': 0, 'night_high': 0}

        if 8 <= hour < 20:
            daily_data[date]['day'] += 1
            if record.get('alarm_level', 0) >= 4:
                daily_data[date]['day_high'] += 1
        else:
            daily_data[date]['night'] += 1
            if record.get('alarm_level', 0) >= 4:
                daily_data[date]['night_high'] += 1

    result = []
    for date in sorted(daily_data.keys()):
        d = daily_data[date]
        result.append({
            "date": date,
            "day_alarms": d['day'],
            "night_alarms": d['night'],
            "day_high": d['day_high'],
            "night_high": d['night_high']
        })

    return result


def main():
    """启动 FastAPI 服务器"""
    import uvicorn

    port = int(os.environ.get("PYTHON_API_PORT", "8001"))
    print(f"启动 ICU Alarm Fatigue API 服务: http://localhost:{port}")
    print(f"数据目录: {DATA_DIR}")
    print(f"默认 CSV: {DEFAULT_CSV}")

    uvicorn.run(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()