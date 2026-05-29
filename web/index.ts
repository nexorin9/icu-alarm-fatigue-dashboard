/**
 * ICU Alarm Fatigue Dashboard - Web API 服务
 * 提供 REST API 调用 Python 分析引擎返回 JSON
 * 支持两种模式：
 *   1. 直接调用 Python FastAPI (PYTHON_API_URL 设置时)
 *   2. 通过子进程执行 Python 脚本 (默认)
 */

import express, { Request, Response } from 'express';
import cors from 'cors';
import axios from 'axios';
import { execSync } from 'child_process';
import * as fs from 'fs';
import * as path from 'path';

const app = express();
const PORT = process.env.NODE_API_PORT || 3000;
const PYTHON_API_URL = process.env.PYTHON_API_URL || '';

// Middleware
app.use(cors());
app.use(express.json());

// Static file serving - serve the dashboard HTML
const publicPath = path.join(__dirname, 'public');
app.use(express.static(publicPath));

// Project root path (icu-alarm-fatigue-dashboard/)
const projectRoot = path.resolve(__dirname, '../..');

// Helper to call Python FastAPI (when PYTHON_API_URL is set)
async function callPythonFastAPI(endpoint: string, params: Record<string, string> = {}): Promise<any> {
  const url = new URL(endpoint, PYTHON_API_URL);
  Object.keys(params).forEach(key => url.searchParams.set(key, params[key]));
  const response = await axios.get(url.toString(), { timeout: 15000 });
  return response.data;
}

// Helper to call Python engine via subprocess and get JSON result
function callPythonEngine(scriptName: string, scriptContent: string): any {
  const scriptPath = path.join(projectRoot, scriptName);
  fs.writeFileSync(scriptPath, scriptContent, 'utf-8');
  try {
    const result = execSync(`python "${scriptPath}"`, {
      encoding: 'utf-8',
      cwd: projectRoot,
      timeout: 30000
    });
    return JSON.parse(result.trim());
  } finally {
    if (fs.existsSync(scriptPath)) {
      fs.unlinkSync(scriptPath);
    }
  }
}

// GET /api/alarms - 获取原始报警数据
app.get('/api/alarms', (req: Request, res: Response) => {
  try {
    const { bed_id, start_date, end_date, limit = '1000' } = req.query;
    const limitNum = parseInt(limit as string, 10);

    const bedFilter = bed_id ? `record_dicts = [r for r in record_dicts if r['bed_id'] == '${bed_id}']\n` : '';
    const limitLine = `record_dicts = record_dicts[:${limitNum}]`;

    const script = `
import sys
import os
src_path = os.path.join('${projectRoot.replace(/\\/g, '/')}', 'src')
sys.path.insert(0, src_path)
from data_loader import DataLoader
import json

csv_path = os.path.join('${projectRoot.replace(/\\/g, '/')}', 'data', 'icu_alarms_sample.csv')
loader = DataLoader(csv_path)
records = loader.load_csv()
record_dicts = [r.to_dict() for r in records]

${bedFilter}
${limitLine}

print(json.dumps(record_dicts))
`;

    const data = callPythonEngine('api_alarms_temp.py', script);
    res.json({ success: true, data });
  } catch (error: any) {
    console.error('Error in /api/alarms:', error);
    res.status(500).json({ success: false, error: error.message });
  }
});

// GET /api/fatigue/:bed_id - 获取指定床位的疲劳指数详情
app.get('/api/fatigue/:bed_id', async (req: Request, res: Response) => {
  try {
    const { bed_id } = req.params;

    // 使用 Python FastAPI (当 PYTHON_API_URL 设置时)
    if (PYTHON_API_URL) {
      const data = await callPythonFastAPI(`/fatigue/${bed_id}`);
      return res.json({ success: true, data });
    }

    // 默认：使用子进程执行 Python 脚本
    const prSlash = projectRoot.replace(/\\/g, '/');

    const script = `
import sys
import os
src_path = os.path.join('${prSlash}', 'src')
sys.path.insert(0, src_path)
from data_loader import DataLoader
from fatigue_engine import AlarmFatigueEngine
from ewma_engine import EWMA
from spc_rules import SPCChecker
import json

csv_path = os.path.join('${prSlash}', 'data', 'icu_alarms_sample.csv')
loader = DataLoader(csv_path)
records = loader.load_csv()
record_dicts = [r.to_dict() for r in records]

# Filter by bed
record_dicts = [r for r in record_dicts if r['bed_id'] == '${bed_id}']

engine = AlarmFatigueEngine()
ewma = EWMA(lambda_=0.2)
spc = SPCChecker()

# Aggregate by day for EWMA
from collections import defaultdict
daily_alarms = defaultdict(int)
for r in record_dicts:
    day = r['timestamp'][:10]  # YYYY-MM-DD
    daily_alarms[day] += 1

sorted_days = sorted(daily_alarms.keys())
alarm_counts = [daily_alarms[d] for d in sorted_days]

# Compute EWMA - needs bed_id, values list, and timestamps
ewma_results = ewma.calculate_ewma('${bed_id}', alarm_counts, sorted_days)
ewma_values = [r.ewma_value for r in ewma_results]

# Compute control limits using EWMA variance
if len(ewma_results) >= 2:
    mean = sum(ewma_values) / len(ewma_values)
    variance = sum((x - mean) ** 2 for x in ewma_values) / len(ewma_values)
    std = variance ** 0.5
    ucl = mean + 3 * std
    lcl = max(0, mean - 3 * std)
else:
    mean = alarm_counts[0] if alarm_counts else 0
    ucl = mean * 1.5
    lcl = 0

# Compute fatigue index - needs bed_id
fatigue = engine.compute_fatigue_index(record_dicts, '${bed_id}')

# Detect hotspots - needs bed_id, hourly_values, timestamps
hotspot_alerts = spc.detect_fatigue_hotspots('${bed_id}', alarm_counts, sorted_days)
hotspots = [a.description for a in hotspot_alerts]

# Trend: compare last 3 days vs previous 3 days
trend = 'stable'
if len(sorted_days) >= 6:
    recent = sum(alarm_counts[-3:]) / 3
    older = sum(alarm_counts[-6:-3]) / 3
    if recent > older * 1.5:
        trend = 'increasing'
    elif recent < older * 0.5:
        trend = 'decreasing'

result = {
    'bed_id': '${bed_id}',
    'fatigue_index': fatigue.fatigue_score,
    'total_alarms': len(record_dicts),
    'high_alarm_ratio': fatigue.high_ratio,
    'ewma_values': ewma_values,
    'ucl': ucl,
    'lcl': lcl,
    'mean': mean,
    'is_hotspot': len(hotspots) > 0,
    'hotspots': hotspots,
    'trend': trend,
    'daily_counts': dict(daily_alarms)
}

print(json.dumps(result))
`;

    const data = callPythonEngine('api_fatigue_temp.py', script);
    res.json({ success: true, data });
  } catch (error: any) {
    console.error(`Error in /api/fatigue/${req.params.bed_id}:`, error);
    res.status(500).json({ success: false, error: error.message });
  }
});

// GET /api/heatmap - 获取所有床位 24 小时报警热力图数据
app.get('/api/heatmap', async (req: Request, res: Response) => {
  try {
    // 使用 Python FastAPI (当 PYTHON_API_URL 设置时)
    if (PYTHON_API_URL) {
      const data = await callPythonFastAPI('/heatmap');
      return res.json({ success: true, data });
    }

    // 默认：使用子进程执行 Python 脚本
    const prSlash = projectRoot.replace(/\\/g, '/');

    const script = `
import sys
import os
src_path = os.path.join('${prSlash}', 'src')
sys.path.insert(0, src_path)
from data_loader import DataLoader
import json
from collections import defaultdict

csv_path = os.path.join('${prSlash}', 'data', 'icu_alarms_sample.csv')
loader = DataLoader(csv_path)
records = loader.load_csv()
record_dicts = [r.to_dict() for r in records]

hourly_data = defaultdict(lambda: defaultdict(int))
beds = sorted(loader.get_beds())

for r in record_dicts:
    ts = r['timestamp']
    hour = int(ts[11:13]) if len(ts) >= 13 else 0
    hourly_data[r['bed_id']][hour] += 1

max_count = 0
for bed_id in beds:
    for hour in range(24):
        max_count = max(max_count, hourly_data[bed_id][hour])

heatmap = {}
for bed_id in beds:
    heatmap[bed_id] = [hourly_data[bed_id][h] for h in range(24)]

result = {
    'beds': beds,
    'hours': list(range(24)),
    'data': heatmap,
    'max_count': max_count
}

print(json.dumps(result))
`;

    const data = callPythonEngine('api_heatmap_temp.py', script);
    res.json({ success: true, data });
  } catch (error: any) {
    console.error('Error in /api/heatmap:', error);
    res.status(500).json({ success: false, error: error.message });
  }
});

// GET /api/shifts/:bed_id - 获取床位白班/夜班对比数据
app.get('/api/shifts/:bed_id', async (req: Request, res: Response) => {
  try {
    const { bed_id } = req.params;

    // 使用 Python FastAPI (当 PYTHON_API_URL 设置时)
    if (PYTHON_API_URL) {
      const data = await callPythonFastAPI(`/shifts/${bed_id}`);
      return res.json({ success: true, data });
    }

    // 默认：使用子进程执行 Python 脚本
    const prSlash = projectRoot.replace(/\\/g, '/');

    const script = `
import sys
import os
src_path = os.path.join('${prSlash}', 'src')
sys.path.insert(0, src_path)
from data_loader import DataLoader
from fatigue_engine import AlarmFatigueEngine
import json
from collections import defaultdict

csv_path = os.path.join('${prSlash}', 'data', 'icu_alarms_sample.csv')
loader = DataLoader(csv_path)
records = loader.load_csv()
record_dicts = [r.to_dict() for r in records]

# Filter by bed
record_dicts = [r for r in record_dicts if r['bed_id'] == '${bed_id}']

engine = AlarmFatigueEngine()
result = engine.compute_shift_comparison(record_dicts)

# Build daily breakdown
daily = defaultdict(lambda: {'day': 0, 'night': 0})
for r in record_dicts:
    ts = r['timestamp']
    hour = int(ts[11:13]) if len(ts) >= 13 else 0
    day = ts[:10]
    if 8 <= hour < 20:
        daily[day]['day'] += 1
    else:
        daily[day]['night'] += 1

# Format result for frontend
output = {
    'day_alarms': result['day']['total_alarms'],
    'night_alarms': result['night']['total_alarms'],
    'fatigue_index': result['comparison']['more_fatigue_shift'] == 'day'
        and result['day']['fatigue_score'] or result['night']['fatigue_score'],
    'daily': dict(sorted(daily.items()))
}

print(json.dumps(output))
`;

    const data = callPythonEngine('api_shifts_temp.py', script);
    res.json({ success: true, data });
  } catch (error: any) {
    console.error(`Error in /api/shifts/${req.params.bed_id}:`, error);
    res.status(500).json({ success: false, error: error.message });
  }
});

// GET /api/alarm-types - 获取报警类型统计
app.get('/api/alarm-types', async (req: Request, res: Response) => {
  try {
    const { bed_id } = req.query;

    // 使用 Python FastAPI (当 PYTHON_API_URL 设置时)
    if (PYTHON_API_URL) {
      const params: Record<string, string> = {};
      if (bed_id) params.bed_id = bed_id as string;
      const data = await callPythonFastAPI('/alarm-types', params);
      return res.json({ success: true, data });
    }

    // 默认：使用子进程执行 Python 脚本
    const prSlash = projectRoot.replace(/\\/g, '/');
    const bedFilter = bed_id ? `record_dicts = [r for r in record_dicts if r['bed_id'] == '${bed_id}']\n` : '';

    const script = `
import sys
import os
src_path = os.path.join('${prSlash}', 'src')
sys.path.insert(0, src_path)
from data_loader import DataLoader
import json
from collections import defaultdict

csv_path = os.path.join('${prSlash}', 'data', 'icu_alarms_sample.csv')
loader = DataLoader(csv_path)
records = loader.load_csv()
record_dicts = [r.to_dict() for r in records]

${bedFilter}
type_stats = defaultdict(lambda: {'total': 0, 'high_count': 0, 'levels': defaultdict(int)})
for r in record_dicts:
    alarm_type = r['alarm_type']
    type_stats[alarm_type]['total'] += 1
    if r['alarm_level'] >= 4:
        type_stats[alarm_type]['high_count'] += 1
    type_stats[alarm_type]['levels'][r['alarm_level']] += 1

result = {}
for alarm_type, stats in type_stats.items():
    total = stats['total']
    high_count = stats['high_count']
    result[alarm_type] = {
        'total': total,
        'high_count': high_count,
        'high_ratio': round(high_count / total * 100, 1) if total > 0 else 0,
        'levels': dict(stats['levels'])
    }

sorted_result = dict(sorted(result.items(), key=lambda x: x[1]['total'], reverse=True))
print(json.dumps(sorted_result))
`;

    const data = callPythonEngine('api_alarm_types_temp.py', script);
    res.json({ success: true, data });
  } catch (error: any) {
    console.error('Error in /api/alarm-types:', error);
    res.status(500).json({ success: false, error: error.message });
  }
});

// GET /api/trend/:bed_id - 获取床位每日疲劳指数趋势
app.get('/api/trend/:bed_id', async (req: Request, res: Response) => {
  try {
    const { bed_id } = req.params;

    // 使用 Python FastAPI (当 PYTHON_API_URL 设置时)
    // Python FastAPI /fatigue/{bed_id} 包含 trend_data 字段
    if (PYTHON_API_URL) {
      const data = await callPythonFastAPI(`/fatigue/${bed_id}`);
      return res.json({ success: true, data: data.trend_data || [] });
    }

    // 默认：使用子进程执行 Python 脚本
    const prSlash = projectRoot.replace(/\\/g, '/');

    const script = `
import sys
import os
src_path = os.path.join('${prSlash}', 'src')
sys.path.insert(0, src_path)
from data_loader import DataLoader
from fatigue_engine import AlarmFatigueEngine
import json
from collections import defaultdict

csv_path = os.path.join('${prSlash}', 'data', 'icu_alarms_sample.csv')
loader = DataLoader(csv_path)
records = loader.load_csv()
record_dicts = [r.to_dict() for r in records]

# Filter by bed
record_dicts = [r for r in record_dicts if r['bed_id'] == '${bed_id}']

# Group by day
daily_records = defaultdict(list)
for r in record_dicts:
    day = r['timestamp'][:10]
    daily_records[day].append(r)

sorted_days = sorted(daily_records.keys())
engine = AlarmFatigueEngine()

trend_data = []
for day in sorted_days:
    day_records = daily_records[day]
    fatigue = engine.compute_fatigue_index(day_records, bed_id='${bed_id}')
    total = len(day_records)
    high_count = sum(1 for r in day_records if r['alarm_level'] >= 4)
    trend_data.append({
        'date': day,
        'fatigue_index': fatigue.fatigue_score,
        'total_alarms': total,
        'high_alarms': high_count,
        'high_ratio': round(high_count / total * 100, 1) if total > 0 else 0
    })

print(json.dumps(trend_data))
`;

    const data = callPythonEngine('api_trend_temp.py', script);
    res.json({ success: true, data });
  } catch (error: any) {
    console.error(`Error in /api/trend/${req.params.bed_id}:`, error);
    res.status(500).json({ success: false, error: error.message });
  }
});

// Health check endpoint
app.get('/api/health', (req: Request, res: Response) => {
  res.json({ status: 'ok', timestamp: new Date().toISOString() });
});

// Start server
app.listen(PORT, () => {
  console.log(`ICU Alarm Fatigue Dashboard Web API running on http://localhost:${PORT}`);
  console.log(`Available endpoints:`);
  console.log(`  GET /api/health`);
  console.log(`  GET /api/alarms`);
  console.log(`  GET /api/fatigue/:bed_id`);
  console.log(`  GET /api/heatmap`);
  console.log(`  GET /api/shifts/:bed_id`);
  console.log(`  GET /api/alarm-types`);
  console.log(`  GET /api/trend/:bed_id`);
});

export default app;