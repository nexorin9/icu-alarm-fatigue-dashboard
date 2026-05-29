/**
 * ICU Alarm Fatigue Dashboard - CLI 模块
 * 实现时报热力图命令：将每床位 24 小时报警分布用 ASCII 色块显示
 * 支持 --watch 参数实现实时监控模式
 */

import * as fs from 'fs';
import * as path from 'path';
import { execSync } from 'child_process';
import chalk from 'chalk';

// ANSI color codes for heat levels (from cool to hot)
const HEAT_COLORS = {
  none: '\x1b[94m',      // blue - no alarms
  low: '\x1b[92m',       // green - low
  medium: '\x1b[33m',   // yellow - medium
  high: '\x1b[31m',     // red - high
  critical: '\x1b[35m',  // magenta - critical
};
const RESET = '\x1b[0m';

// Helper to colorize a cell based on alarm count
function getHeatColor(count: number, maxCount: number): string {
  if (count === 0) return HEAT_COLORS.none;
  const ratio = count / maxCount;
  if (ratio < 0.2) return HEAT_COLORS.low;
  if (ratio < 0.5) return HEAT_COLORS.medium;
  if (ratio < 0.8) return HEAT_COLORS.high;
  return HEAT_COLORS.critical;
}

// Get data from Python engine
function getAnalysisData(): any {
  try {
    const projectRoot = path.resolve(__dirname, '..', '..');
    const scriptPath = path.join(projectRoot, 'cli_heatmap_temp.py');

    // Write Python script to temp file
    // Use forward slashes for Python compatibility on Windows
    const pythonScript = `
import sys
import os
src_path = os.path.join('${projectRoot.replace(/\\/g, '/')}', 'src')
sys.path.insert(0, src_path)
from data_loader import DataLoader
import json
from collections import defaultdict

csv_path = os.path.join('${projectRoot.replace(/\\/g, '/')}', 'data', 'icu_alarms_sample.csv')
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

result = json.dumps({
    'beds': beds,
    'heatmap': heatmap,
    'max_count': max_count
})
print(result)
`;

    fs.writeFileSync(scriptPath, pythonScript, 'utf-8');
    const result = execSync(`python "${scriptPath}"`, {
      encoding: 'utf-8',
      cwd: projectRoot
    });
    fs.unlinkSync(scriptPath); // Clean up temp file
    return JSON.parse(result.trim());
  } catch (e: any) {
    console.error(chalk.red('Error calling Python engine:'), e.message);
    if (e.stdout) console.error(chalk.gray('stdout:'), e.stdout);
    if (e.stderr) console.error(chalk.gray('stderr:'), e.stderr);
    process.exit(1);
  }
}

// Render ASCII heatmap
function renderHeatmap(data: { beds: string[], heatmap: Record<string, number[]>, max_count: number }): void {
  const { beds, heatmap, max_count } = data;

  // Header row: hours
  console.log('\n' + chalk.bold('=' .repeat(80)));
  console.log(chalk.bold('ICU 床位 24 小时报警热力图 (ASCII)'));
  console.log(chalk.bold('=' .repeat(80)));

  // Hour labels
  let hourLabels = '           ';
  for (let h = 0; h < 24; h++) {
    hourLabels += (h % 6 === 0) ? String(h).padStart(2) : '  ';
  }
  console.log(chalk.cyan(hourLabels));

  // Separator
  console.log(chalk.gray('-'.repeat(80)));

  // Each bed row
  for (const bed_id of beds) {
    const counts = heatmap[bed_id] || [];
    let row = bed_id.padEnd(11);

    for (let h = 0; h < 24; h++) {
      const count = counts[h] || 0;
      const color = getHeatColor(count, max_count);
      const char = count === 0 ? '·' : (count < 10 ? String(count) : '#');
      row += `${color}${char}${RESET} `;
    }

    // Add legend indicator
    const total = counts.reduce((a: number, b: number) => a + b, 0);
    row += `  ${chalk.gray(`(${total})`)}`;

    console.log(row);
  }

  // Color legend
  console.log(chalk.gray('-'.repeat(80)));
  console.log(chalk.bold('图例:'));
  console.log(`${HEAT_COLORS.none}·${RESET} 无报警  ${HEAT_COLORS.low}1-9${RESET} 低报警  ${HEAT_COLORS.medium}a-d${RESET} 中报警  ${HEAT_COLORS.high}e-#${RESET} 高报警  ${HEAT_COLORS.critical}#${RESET} 极高报警`);
  console.log(chalk.gray(`(数值表示报警次数，# 表示 >= 10)`));
}

// Get alarm types distribution data from Python engine
function getAlarmTypesData(bedId?: string): any {
  try {
    const projectRoot = path.resolve(__dirname, '..', '..');
    const scriptPath = path.join(projectRoot, 'cli_alarm_types_temp.py');

    const pythonScript = `
import sys
import os
src_path = os.path.join('${projectRoot.replace(/\\/g, '/')}', 'src')
sys.path.insert(0, src_path)
from data_loader import DataLoader
import json
from collections import defaultdict

csv_path = os.path.join('${projectRoot.replace(/\\/g, '/')}', 'data', 'icu_alarms_sample.csv')
loader = DataLoader(csv_path)
records = loader.load_csv()
record_dicts = [r.to_dict() for r in records]

${bedId ? `record_dicts = [r for r in record_dicts if r['bed_id'] == '${bedId}']` : ''}

type_stats = defaultdict(lambda: {'total': 0, 'high_ratio': 0, 'levels': defaultdict(int)})
for r in record_dicts:
    alarm_type = r['alarm_type']
    type_stats[alarm_type]['total'] += 1
    type_stats[alarm_type]['levels'][r['alarm_level']] += 1
    if r['alarm_level'] >= 4:
        type_stats[alarm_type]['high_ratio'] += 1

result = {}
for alarm_type, stats in type_stats.items():
    total = stats['total']
    high_count = stats['high_ratio']
    result[alarm_type] = {
        'total': total,
        'high_count': high_count,
        'high_ratio': round(high_count / total * 100, 1) if total > 0 else 0,
        'levels': dict(stats['levels'])
    }

sorted_result = dict(sorted(result.items(), key=lambda x: x[1]['total'], reverse=True))
print(json.dumps(sorted_result))
`;

    fs.writeFileSync(scriptPath, pythonScript, 'utf-8');
    const result = execSync(`python "${scriptPath}"`, {
      encoding: 'utf-8',
      cwd: projectRoot
    });
    fs.unlinkSync(scriptPath);
    return JSON.parse(result.trim());
  } catch (e: any) {
    console.error(chalk.red('Error calling Python engine:'), e.message);
    if (e.stdout) console.error(chalk.gray('stdout:'), e.stdout);
    if (e.stderr) console.error(chalk.gray('stderr:'), e.stderr);
    process.exit(1);
  }
}

// Render ASCII pie chart
function renderPieChart(data: Record<string, number>, maxWidth: number = 40): void {
  const entries = Object.entries(data).sort((a, b) => b[1] - a[1]);
  const total = entries.reduce((sum, [, v]) => sum + v, 0);
  if (total === 0) return;

  const colors = ['\x1b[31m', '\x1b[33m', '\x1b[32m', '\x1b[36m', '\x1b[35m', '\x1b[34m'];
  const RESET = '\x1b[0m';
  const GRAY = '\x1b[90m';

  console.log(chalk.bold('\n报警类型分布 (ASCII 饼图):\n'));

  let cumulative = 0;
  for (let i = 0; i < entries.length; i++) {
    const [name, value] = entries[i];
    const pct = value / total;
    const barLen = Math.round(pct * maxWidth);
    const filled = '█'.repeat(barLen);
    const empty = '░'.repeat(maxWidth - barLen);
    const color = colors[i % colors.length];

    console.log(`${color}${filled}${GRAY}${empty}${RESET} ${name} ${chalk.yellow(`${(pct * 100).toFixed(1)}%`)} (${value})`);
  }
}

// Render alarm types distribution
function renderAlarmTypes(data: any, bedId?: string): void {
  console.log(chalk.bold('='.repeat(70)));
  console.log(chalk.bold(`报警类型分布报表${bedId ? ` (床位: ${bedId})` : ''}`));
  console.log(chalk.bold('='.repeat(70)));

  const entries = Object.entries(data);
  if (entries.length === 0) {
    console.log(chalk.yellow('未找到报警数据'));
    return;
  }

  // Summary table header
  console.log(chalk.cyan('\n类型') + ' '.repeat(25) + chalk.cyan('总数') + ' '.padStart(6) + chalk.cyan('高危') + ' '.padStart(6) + chalk.cyan('高危%'));
  console.log(chalk.gray('-'.repeat(70)));

  const typeData: Record<string, number> = {};
  for (const [alarmType, stats] of entries) {
    const { total, high_count, high_ratio } = stats as any;
    typeData[alarmType] = total;

    const levelBars = [];
    const levels = (stats as any).levels;
    for (let lvl = 5; lvl >= 1; lvl--) {
      const count = levels[String(lvl)] || 0;
      levelBars.push(`${lvl}:${count}`);
    }

    console.log(
      alarmType.padEnd(26) +
      String(total).padStart(6) +
      String(high_count).padStart(8) +
      `${high_ratio}%`.padStart(8)
    );
  }

  // ASCII pie chart
  renderPieChart(typeData);
}

// Get shift comparison data from Python engine
function getShiftComparisonData(bedId?: string): any {
  try {
    const projectRoot = path.resolve(__dirname, '..', '..');
    const scriptPath = path.join(projectRoot, 'cli_shift_compare_temp.py');
    const prSlash = projectRoot.replace(/\\/g, '/');
    const bedFilterStr = bedId ? `record_dicts = [r for r in record_dicts if r['bed_id'] == '${bedId}']` : '';
    const bedIdBool = bedId ? 'True' : 'False';

    const pythonScript = `
import sys
import os
src_path = os.path.join('${prSlash}', 'src')
sys.path.insert(0, src_path)
from data_loader import DataLoader
from fatigue_engine import AlarmFatigueEngine
import json

csv_path = os.path.join('${prSlash}', 'data', 'icu_alarms_sample.csv')
loader = DataLoader(csv_path)
records = loader.load_csv()
record_dicts = [r.to_dict() for r in records]

${bedFilterStr}

engine = AlarmFatigueEngine()

if ${bedIdBool} and len(record_dicts) > 0:
    result = engine.compute_shift_comparison(record_dicts)
else:
    # Aggregate by bed first, then compute shift comparison for each
    bed_records = engine.aggregate_by_bed(record_dicts)
    results = {}
    for bed_id, recs in bed_records.items():
        results[bed_id] = engine.compute_shift_comparison(recs)
    result = {'by_bed': results}

print(json.dumps(result))
`;

    fs.writeFileSync(scriptPath, pythonScript, 'utf-8');
    const result = execSync(`python "${scriptPath}"`, {
      encoding: 'utf-8',
      cwd: projectRoot
    });
    fs.unlinkSync(scriptPath);
    return JSON.parse(result.trim());
  } catch (e: any) {
    console.error(chalk.red('Error calling Python engine:'), e.message);
    if (e.stdout) console.error(chalk.gray('stdout:'), e.stdout);
    if (e.stderr) console.error(chalk.gray('stderr:'), e.stderr);
    process.exit(1);
  }
}

// Render shift comparison display
function renderShiftComparison(data: any, bedId?: string): void {
  console.log(chalk.bold('='.repeat(70)));
  console.log(chalk.bold(`白班/夜班对比报表${bedId ? ` (床位: ${bedId})` : ''}`));
  console.log(chalk.bold('='.repeat(70)));

  const GRAY = '\x1b[90m';
  const GREEN = '\x1b[92m';
  const YELLOW = '\x1b[33m';
  const RED = '\x1b[31m';
  const RESET = '\x1b[0m';
  const CYAN = '\x1b[36m';

  if (bedId) {
    // Single bed comparison
    const day = data.day;
    const night = data.night;
    const comparison = data.comparison;

    console.log(chalk.cyan('\n班次          ') + '总报警'.padStart(8) + '高危报警'.padStart(10) + '高危占比'.padStart(10) + '疲劳指数'.padStart(10));
    console.log(chalk.gray('-'.repeat(55)));

    const dayHighRatio = day.high_alarms / day.total_alarms * 100;
    const nightHighRatio = night.high_alarms / night.total_alarms * 100;

    console.log(
      '白班 (08-20)'.padEnd(14) +
      String(day.total_alarms).padStart(8) +
      String(day.high_alarms).padStart(10) +
      `${dayHighRatio.toFixed(1)}%`.padStart(10) +
      `${day.fatigue_score.toFixed(1)}`.padStart(10)
    );
    console.log(
      '夜班 (20-08)'.padEnd(14) +
      String(night.total_alarms).padStart(8) +
      String(night.high_alarms).padStart(10) +
      `${nightHighRatio.toFixed(1)}%`.padStart(10) +
      `${night.fatigue_score.toFixed(1)}`.padStart(10)
    );

    console.log(chalk.gray('-'.repeat(55)));
    const moreFatigueShift = comparison.more_fatigue_shift === 'day' ? '白班更疲劳' : '夜班更疲劳';
    const diffSymbol = comparison.difference > 10 ? '⚠' : '';
    console.log(chalk.bold(`\n结论: ${moreFatigueShift} ${diffSymbol}`));
    console.log(chalk.gray(`疲劳指数差异: ${comparison.difference.toFixed(1)}`));
  } else {
    // All beds comparison
    const byBed = data.by_bed || {};
    const beds = Object.keys(byBed).sort();

    console.log(chalk.cyan('\n床位        ') + '白班报警'.padStart(10) + '夜班报警'.padStart(10) + '白班指数'.padStart(10) + '夜班指数'.padStart(10) + '更疲劳班次'.padStart(12));
    console.log(chalk.gray('-'.repeat(70)));

    for (const b of beds) {
      const d = byBed[b];
      const day = d.day;
      const night = d.night;
      const more = d.comparison.more_fatigue_shift === 'day' ? '白班 🔥' : '夜班 🔥';

      console.log(
        b.padEnd(12) +
        String(day.total_alarms).padStart(10) +
        String(night.total_alarms).padStart(10) +
        `${day.fatigue_score.toFixed(1)}`.padStart(10) +
        `${night.fatigue_score.toFixed(1)}`.padStart(10) +
        more.padStart(12)
      );
    }
  }
}

// Get alarm details with filtering and pagination
interface AlarmDetailFilters {
  bedId?: string;
  hour?: number;
  level?: number;
  page: number;
  limit: number;
}

interface AlarmDetailResult {
  records: Array<{
    bed_id: string;
    timestamp: string;
    alarm_level: number;
    alarm_type: string;
    device_id: string;
    nurse_id: string;
  }>;
  total: number;
  page: number;
  limit: number;
  total_pages: number;
}

function getAlarmDetails(filters: AlarmDetailFilters): AlarmDetailResult {
  try {
    const projectRoot = path.resolve(__dirname, '..', '..');
    const scriptPath = path.join(projectRoot, 'cli_alarm_detail_temp.py');
    const projectName = 'icu-alarm-fatigue-dashboard';
    const prSlash = projectRoot.replace(/\\/g, '/');
    const projectSlash = prSlash + '/' + projectName;

    const bedFilter = filters.bedId ? `records = [r for r in records if r.bed_id == '${filters.bedId}']` : '';
    const hourFilter = filters.hour !== undefined ? `records = [r for r in records if r.timestamp.hour == ${filters.hour}]` : '';
    const levelFilter = filters.level !== undefined ? `records = [r for r in records if r.alarm_level >= ${filters.level}]` : '';
    const offset = (filters.page - 1) * filters.limit;

    const pythonScript = `
import sys
import os
src_path = os.path.join('${projectSlash}', 'src')
sys.path.insert(0, src_path)
from data_loader import DataLoader
import json

csv_path = os.path.join('${projectSlash}', 'data', 'icu_alarms_sample.csv')
loader = DataLoader(csv_path)
records = loader.load_csv()

${bedFilter}
${hourFilter}
${levelFilter}

total = len(records)
total_pages = (total + ${filters.limit} - 1) // ${filters.limit}
offset = ${offset}
page_limit = ${filters.limit}

paginated = records[offset:offset + page_limit]

result = {
    'records': [r.to_dict() for r in paginated],
    'total': total,
    'page': ${filters.page},
    'limit': page_limit,
    'total_pages': total_pages
}
print(json.dumps(result))
`;

    fs.writeFileSync(scriptPath, pythonScript, 'utf-8');
    const result = execSync(`python "${scriptPath}"`, {
      encoding: 'utf-8',
      cwd: projectRoot
    });
    fs.unlinkSync(scriptPath);
    return JSON.parse(result.trim());
  } catch (e: any) {
    console.error(chalk.red('Error calling Python engine:'), e.message);
    if (e.stdout) console.error(chalk.gray('stdout:'), e.stdout);
    if (e.stderr) console.error(chalk.gray('stderr:'), e.stderr);
    process.exit(1);
  }
}

// Render alarm details display
function renderAlarmDetails(result: AlarmDetailResult, bedId?: string, hour?: number, level?: number): void {
  console.log(chalk.bold('='.repeat(100)));
  console.log(chalk.bold('报警详情查询'));
  console.log(chalk.bold('='.repeat(100)));

  // Filters applied
  const filters: string[] = [];
  if (bedId) filters.push(`床位: ${bedId}`);
  if (hour !== undefined) filters.push(`小时: ${hour}`);
  if (level !== undefined) filters.push(`级别≥${level}`);
  if (filters.length > 0) {
    console.log(chalk.cyan('筛选条件: ') + filters.join(' | '));
  }

  // Summary
  console.log(chalk.gray(`共 ${result.total} 条记录，第 ${result.page}/${result.total_pages} 页，每页 ${result.limit} 条`));
  console.log(chalk.gray('-'.repeat(100)));

  if (result.records.length === 0) {
    console.log(chalk.yellow('未找到匹配的报警记录'));
    return;
  }

  // Table header
  const header = '床位'.padEnd(10) + '时间'.padEnd(22) + '级别'.padEnd(8) + '类型'.padEnd(18) + '设备ID'.padEnd(12) + '护士ID';
  console.log(chalk.cyan(header));
  console.log(chalk.gray('-'.repeat(100)));

  // Records
  const levelColors: Record<number, string> = {
    1: '\x1b[94m',  // blue - info
    2: '\x1b[92m',  // green - low
    3: '\x1b[33m',  // yellow - medium
    4: '\x1b[31m',  // red - high
    5: '\x1b[35m',  // magenta - critical
  };
  const RESET = '\x1b[0m';

  for (const rec of result.records) {
    const levelStr = String(rec.alarm_level).padEnd(8);
    const timeStr = rec.timestamp.padEnd(22);
    const typeStr = rec.alarm_type.padEnd(18);
    const bedStr = rec.bed_id.padEnd(10);
    const deviceStr = rec.device_id.padEnd(12);

    console.log(
      bedStr +
      timeStr +
      levelColors[rec.alarm_level] + levelStr + RESET +
      typeStr +
      deviceStr +
      rec.nurse_id
    );
  }

  console.log(chalk.gray('-'.repeat(100)));

  // Pagination info
  if (result.total_pages > 1) {
    const pages: string[] = [];
    for (let p = 1; p <= result.total_pages; p++) {
      if (p === result.page) {
        pages.push(chalk.bold(`[${p}]`));
      } else {
        pages.push(`${p}`);
      }
    }
    console.log(chalk.yellow('页码: ') + pages.join(' '));
  }
}

// File watcher using polling
function watchDataDirectory(callback: () => void, intervalMs: number = 30000): NodeJS.Timeout {
  const dataDir = path.join(__dirname, '..', 'data');
  let lastModified = 0;

  // Get initial file modification times
  if (fs.existsSync(dataDir)) {
    const files = fs.readdirSync(dataDir);
    for (const file of files) {
      if (file.endsWith('.csv')) {
        const stats = fs.statSync(path.join(dataDir, file));
        if (stats.mtimeMs > lastModified) {
          lastModified = stats.mtimeMs;
        }
      }
    }
  }

  console.log(chalk.blue(`[Watch] 开始监控 data/ 目录变化（轮询间隔: ${intervalMs / 1000}秒）...`));

  return setInterval(() => {
    let currentModified = 0;
    if (fs.existsSync(dataDir)) {
      const files = fs.readdirSync(dataDir);
      for (const file of files) {
        if (file.endsWith('.csv')) {
          const stats = fs.statSync(path.join(dataDir, file));
          if (stats.mtimeMs > currentModified) {
            currentModified = stats.mtimeMs;
          }
        }
      }
    }

    if (currentModified > lastModified) {
      lastModified = currentModified;
      console.log(chalk.green(`\n[Watch] 检测到数据变化，重新运行分析...\n`));
      callback();
    }
  }, intervalMs);
}

// Main entry point
function main() {
  const args = process.argv.slice(2);

  // Parse --bed parameter
  let specificBed: string | null = null;
  const bedIndex = args.indexOf('--bed');
  if (bedIndex !== -1 && args[bedIndex + 1]) {
    specificBed = args[bedIndex + 1];
  }

  // Parse --export parameter
  let exportPath: string | null = null;
  let exportFormat: 'json' | 'csv' | null = null;
  const exportIndex = args.indexOf('--export');
  if (exportIndex !== -1 && args[exportIndex + 1]) {
    const format = args[exportIndex + 1];
    if (format === 'json' || format === 'csv') {
      exportFormat = format;
      exportPath = args[exportIndex + 2] || null;
    }
  }

  // Parse --watch parameter
  const watchIndex = args.indexOf('--watch');
  const watchEnabled = watchIndex !== -1;
  let watchIntervalMs = 30000; // Default 30 seconds
  if (watchIndex !== -1 && args[watchIndex + 1]) {
    const intervalSec = parseInt(args[watchIndex + 1], 10);
    if (!isNaN(intervalSec) && intervalSec > 0) {
      watchIntervalMs = intervalSec * 1000;
    }
  }

  // Parse command
  const command = args[0] || 'heatmap';

  if (command === 'alarm-type-dist') {
    console.log(chalk.blue('正在分析报警类型分布...'));
    const data = getAlarmTypesData(specificBed || undefined);
    renderAlarmTypes(data, specificBed || undefined);
    return;
  }

  if (command === 'shift-compare') {
    console.log(chalk.blue('正在分析班次对比...'));
    const bedId = specificBed || undefined;
    const data = getShiftComparisonData(bedId);
    renderShiftComparison(data, bedId);
    return;
  }

  if (command === 'alarm-detail') {
    // Parse alarm-detail specific options
    let detailHour: number | undefined;
    let detailLevel: number | undefined;
    let detailPage = 1;
    let detailLimit = 20;

    const hourIdx = args.indexOf('--hour');
    if (hourIdx !== -1 && args[hourIdx + 1]) {
      detailHour = parseInt(args[hourIdx + 1], 10);
    }

    const levelIdx = args.indexOf('--level');
    if (levelIdx !== -1 && args[levelIdx + 1]) {
      detailLevel = parseInt(args[levelIdx + 1], 10);
    }

    const pageIdx = args.indexOf('--page');
    if (pageIdx !== -1 && args[pageIdx + 1]) {
      detailPage = parseInt(args[pageIdx + 1], 10);
    }

    const limitIdx = args.indexOf('--limit');
    if (limitIdx !== -1 && args[limitIdx + 1]) {
      detailLimit = parseInt(args[limitIdx + 1], 10);
    }

    console.log(chalk.blue('正在查询报警详情...'));
    const filters: AlarmDetailFilters = {
      bedId: specificBed || undefined,
      hour: detailHour,
      level: detailLevel,
      page: detailPage,
      limit: detailLimit
    };
    const data = getAlarmDetails(filters);
    renderAlarmDetails(data, specificBed || undefined, detailHour, detailLevel);
    return;
  }

  // Default: hourly heatmap
  function runHeatmapAnalysis() {
    console.log(chalk.blue('正在分析 ICU 报警数据...'));

    const data = getAnalysisData();

    if (specificBed) {
      // Filter to specific bed
      if (!data.beds.includes(specificBed)) {
        console.error(chalk.red(`床位 ${specificBed} 不存在`));
        process.exit(1);
      }
      data.beds = [specificBed];
    }

    renderHeatmap(data);

    // Export if requested
    if (exportFormat && exportPath) {
      try {
        if (exportFormat === 'json') {
          const exportData = {
            generated_at: new Date().toISOString(),
            beds: data.beds,
            heatmap: data.heatmap,
            max_count: data.max_count,
            summary: {
              total_beds: data.beds.length,
              total_alarms: Object.values(data.heatmap).reduce(
                (sum: number, counts: number[]) => sum + counts.reduce((a: number, b: number) => a + b, 0), 0
              )
            }
          };
          fs.writeFileSync(exportPath, JSON.stringify(exportData, null, 2), 'utf-8');
          console.log(chalk.green(`\n已导出 JSON 到: ${exportPath}`));
        } else if (exportFormat === 'csv') {
          // Export heatmap as CSV: bed_id, hour_0, hour_1, ..., hour_23, total
          const lines: string[] = ['bed_id,' + Array.from({length: 24}, (_, i) => `hour_${i}`).join(',') + ',total'];
          for (const bed_id of data.beds) {
            const counts = data.heatmap[bed_id] || [];
            const total = counts.reduce((a: number, b: number) => a + b, 0);
            lines.push(`${bed_id},${counts.join(',')},${total}`);
          }
          fs.writeFileSync(exportPath, lines.join('\n'), 'utf-8');
          console.log(chalk.green(`\n已导出 CSV 到: ${exportPath}`));
        }
      } catch (e: any) {
        console.error(chalk.red(`导出失败: ${e.message}`));
        process.exit(1);
      }
    }
  }

  if (watchEnabled) {
    // Run once immediately
    runHeatmapAnalysis();

    // Then start watching
    let watcher: NodeJS.Timeout | null = null;
    let isFirstRun = true;

    watcher = watchDataDirectory(() => {
      runHeatmapAnalysis();
    }, watchIntervalMs);

    // Handle interrupt signal
    const cleanup = () => {
      if (watcher) {
        clearInterval(watcher);
        watcher = null;
      }
      console.log(chalk.yellow('\n[Watch] 停止监控，退出程序。'));
      process.exit(0);
    };

    process.on('SIGINT', cleanup);
    process.on('SIGTERM', cleanup);
  } else {
    runHeatmapAnalysis();
  }
}

main();