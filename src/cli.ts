/*
ICU Alarm Fatigue Dashboard - Node.js CLI
彩色命令行报表：调用 Python 分析引擎，解析 JSON 输出，生成彩色表格
*/

import { spawn } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';

// 颜色代码（ANSI）
const colors = {
  reset: '\x1b[0m',
  bright: '\x1b[1m',
  dim: '\x1b[2m',
  red: '\x1b[31m',
  green: '\x1b[32m',
  yellow: '\x1b[33m',
  blue: '\x1b[34m',
  magenta: '\x1b[35m',
  cyan: '\x1b[36m',
  white: '\x1b[37m',
  bgRed: '\x1b[41m',
  bgGreen: '\x1b[42m',
  bgYellow: '\x1b[43m',
};

type AlarmLevel = 1 | 2 | 3 | 4 | 5;

interface AlarmRecord {
  bed_id: string;
  timestamp: string;
  alarm_level: AlarmLevel;
  alarm_type: string;
  device_id: string;
  nurse_id: string;
}

interface FatigueIndex {
  bed_id: string;
  total_alarms: number;
  high_ratio: number;
  effective_alarm_rate: number;
  fatigue_score: number;
  trend: 'up' | 'down' | 'stable';
  trend_percentage: number;
  is_hotspot: boolean;
}

interface SPCHotspotResult {
  summary: {
    total_beds: number;
    total_alarms: number;
    hotspot_count: number;
    avg_fatigue_score: number;
    avg_high_ratio: number;
    hotspot_beds: string[];
  };
  rankings: FatigueIndex[];
  hotspots: FatigueIndex[];
}

/**
 * 调用 Python 分析引擎
 */
function runPythonAnalysis(csvPath: string, outputFormat: 'json' = 'json'): Promise<SPCHotspotResult> {
  return new Promise((resolve, reject) => {
    const scriptPath = path.join(__dirname, '..', 'src', 'cli.py');

    // 检查 Python 脚本是否存在
    if (!fs.existsSync(scriptPath)) {
      reject(new Error(`Python CLI 脚本不存在: ${scriptPath}`));
      return;
    }

    const pythonProcess = spawn('python', [scriptPath, '--input', csvPath, '--output', outputFormat], {
      cwd: path.join(__dirname, '..'),
    });

    let stdout = '';
    let stderr = '';

    pythonProcess.stdout.on('data', (data) => {
      stdout += data.toString();
    });

    pythonProcess.stderr.on('data', (data) => {
      stderr += data.toString();
    });

    pythonProcess.on('close', (code) => {
      if (code !== 0) {
        console.error('Python 引擎错误:', stderr);
        reject(new Error(`Python 进程退出码: ${code}`));
        return;
      }

      try {
        const result = JSON.parse(stdout);
        resolve(result);
      } catch (e) {
        console.error('JSON 解析错误:', stdout);
        reject(e);
      }
    });
  });
}

/**
 * 调用 Python 分析引擎（备用：直接调用模块）
 */
async function runPythonAnalysisDirect(csvPath: string): Promise<SPCHotspotResult> {
  const scriptContent = `
import sys
sys.path.insert(0, 'src')
from data_loader import DataLoader
from fatigue_engine import AlarmFatigueEngine
from spc_rules import SPCChecker
import json
import os

csv_path = sys.argv[1] if len(sys.argv) > 1 else 'data/icu_alarms_sample.csv'
loader = DataLoader(csv_path)
records = loader.load_csv()
record_dicts = [r.to_dict() for r in records]

engine = AlarmFatigueEngine()
checker = SPCChecker()

# 计算所有疲劳指数
fatigue_result = engine.compute_all_fatigue(record_dicts)

# SPC 检测
spc_result = checker.check_all_beds(record_dicts)

# 合并结果
result = {
    'fatigue': fatigue_result,
    'spc': spc_result
}

print(json.dumps(result, ensure_ascii=False, indent=2))
`;

  return new Promise((resolve, reject) => {
    const pythonProcess = spawn('python', ['-c', scriptContent], {
      cwd: path.join(__dirname, '..'),
    });

    let stdout = '';
    let stderr = '';

    pythonProcess.stdout.on('data', (data) => {
      stdout += data.toString();
    });

    pythonProcess.stderr.on('data', (data) => {
      stderr += data.toString();
    });

    pythonProcess.on('close', (code) => {
      if (code !== 0) {
        reject(new Error(`Python 进程退出码: ${code}\n${stderr}`));
        return;
      }

      try {
        const result = JSON.parse(stdout);
        resolve(result);
      } catch (e) {
        reject(e);
      }
    });
  });
}

/**
 * 获取数据文件路径
 */
function getDataPath(dataDir: string = 'data'): string {
  const defaultCsv = path.join(__dirname, '..', dataDir, 'icu_alarms_sample.csv');
  if (fs.existsSync(defaultCsv)) {
    return defaultCsv;
  }
  return defaultCsv;
}

/**
 * 加载本地 CSV 数据（Node.js 直接读取）
 */
function loadCsvDirectly(csvPath: string): AlarmRecord[] {
  const content = fs.readFileSync(csvPath, 'utf-8');
  const lines = content.split('\n').filter(line => line.trim());
  const headers = lines[0].split(',').map(h => h.trim());

  const records: AlarmRecord[] = [];
  for (let i = 1; i < lines.length; i++) {
    const values = lines[i].split(',');
    if (values.length >= headers.length) {
      const record: any = {};
      headers.forEach((header, idx) => {
        if (header === 'alarm_level') {
          record[header] = parseInt(values[idx].trim(), 10) as AlarmLevel;
        } else {
          record[header] = values[idx].trim();
        }
      });
      records.push(record as AlarmRecord);
    }
  }
  return records;
}

/**
 * 计算床位疲劳指数（Node.js 直接计算）
 */
function computeFatigueIndexNode(records: AlarmRecord[]): SPCHotspotResult {
  // 按床位聚合
  const bedMap = new Map<string, AlarmRecord[]>();
  for (const record of records) {
    if (!bedMap.has(record.bed_id)) {
      bedMap.set(record.bed_id, []);
    }
    bedMap.get(record.bed_id)!.push(record);
  }

  const rankings: FatigueIndex[] = [];

  for (const [bed_id, bed_records] of bedMap) {
    const total_alarms = bed_records.length;
    const high_alarms = bed_records.filter(r => r.alarm_level >= 4).length;
    const high_ratio = total_alarms > 0 ? high_alarms / total_alarms : 0;
    const effective_alarms = bed_records.filter(r => r.alarm_level >= 3).length;
    const effective_alarm_rate = total_alarms > 0 ? effective_alarms / total_alarms : 0;

    // 计算疲劳分数
    const base_score = (high_ratio * 2.0 * 0.5 + effective_alarm_rate * 1.0 * 0.3) * 100;
    const alarm_volume_penalty = total_alarms > 100 ? Math.min(20, (total_alarms - 100) * 0.1) :
                                 total_alarms > 50 ? Math.min(10, (total_alarms - 50) * 0.1) : 0;
    const fatigue_score = Math.min(100, base_score + alarm_volume_penalty);

    // 简单趋势判断（基于前后各 25% 数据对比）
    rankings.push({
      bed_id,
      total_alarms,
      high_ratio,
      effective_alarm_rate,
      fatigue_score,
      trend: 'stable',
      trend_percentage: 0,
      is_hotspot: false
    });
  }

  // 排序
  rankings.sort((a, b) => b.fatigue_score - a.fatigue_score);

  // 标记热点：高疲劳 + 高高危比
  const avgScore = rankings.reduce((sum, r) => sum + r.fatigue_score, 0) / rankings.length;
  const avgHighRatio = rankings.reduce((sum, r) => sum + r.high_ratio, 0) / rankings.length;

  for (const r of rankings) {
    r.is_hotspot = r.fatigue_score > avgScore && r.high_ratio > avgHighRatio;
  }

  const hotspots = rankings.filter(r => r.is_hotspot);

  return {
    summary: {
      total_beds: rankings.length,
      total_alarms: records.length,
      hotspot_count: hotspots.length,
      avg_fatigue_score: avgScore,
      avg_high_ratio: avgHighRatio,
      hotspot_beds: hotspots.map(r => r.bed_id)
    },
    rankings,
    hotspots
  };
}

/**
 * 打印彩色表格头部
 */
function printTableHeader(columns: string[], widths: number[]): void {
  const header = columns.map((col, i) => {
    return `${colors.cyan}${col.padEnd(widths[i])}${colors.reset}`;
  }).join(' | ');
  console.log(header);
  console.log(columns.map((_, i) => '─'.repeat(widths[i])).join('─┼─'));
}

/**
 * 打印床位排名报表
 */
function printBedRanking(result: SPCHotspotResult, topN: number = 10): void {
  console.log('\n' + colors.bright + colors.cyan + '='.repeat(70) + colors.reset);
  console.log(colors.bright + '  ICU 报警疲劳指数排名' + colors.reset);
  console.log(colors.cyan + '='.repeat(70) + colors.reset + '\n');

  const columns = ['床位', '总报警', '高危占比', '有效报警率', '疲劳指数', '趋势', '热点'];
  const widths = [10, 10, 12, 12, 12, 8, 8];

  printTableHeader(columns, widths);

  const topBeds = result.rankings.slice(0, topN);
  for (const bed of topBeds) {
    const trendSymbol = bed.trend === 'up' ? '↑' : bed.trend === 'down' ? '↓' : '→';
    const trendColor = bed.trend === 'up' ? colors.red : bed.trend === 'down' ? colors.green : colors.reset;
    const hotspotSymbol = bed.is_hotspot ? '🔥' : '';
    const hotspotColor = bed.is_hotspot ? colors.red : colors.reset;

    const row = [
      colors.bright + bed.bed_id.padEnd(widths[0]) + colors.reset,
      bed.total_alarms.toString().padEnd(widths[1]),
      (bed.high_ratio * 100).toFixed(1).padEnd(widths[2] - 1) + '%',
      (bed.effective_alarm_rate * 100).toFixed(1).padEnd(widths[3] - 1) + '%',
      bed.fatigue_score.toFixed(1).padEnd(widths[4] - 1),
      trendColor + trendSymbol.padEnd(widths[5]) + colors.reset,
      hotspotColor + hotspotSymbol.padEnd(widths[6]) + colors.reset
    ];

    console.log(row.join(' | '));
  }

  console.log('\n' + colors.dim + `（共 ${result.summary.total_beds} 床位，示前 ${topN} 名）` + colors.reset);
}

/**
 * 打印概览统计
 */
function printSummary(result: SPCHotspotResult): void {
  console.log('\n' + colors.bright + colors.magenta + '📊 整体统计' + colors.reset);
  console.log(colors.magenta + '─'.repeat(50) + colors.reset);
  console.log(`  总床位: ${colors.bright}${result.summary.total_beds}${colors.reset}`);
  console.log(`  总报警量: ${colors.bright}${result.summary.total_alarms}${colors.reset}`);
  console.log(`  疲劳热点: ${colors.red}${result.summary.hotspot_count} 床${colors.reset} ${result.summary.hotspot_beds.join(', ')}`);
  console.log(`  平均疲劳指数: ${result.summary.avg_fatigue_score.toFixed(1)}`);
  console.log(`  平均高危占比: ${(result.summary.avg_high_ratio * 100).toFixed(1)}%`);
}

/**
 * 主入口
 */
async function main() {
  console.log(colors.cyan + '╔══════════════════════════════════════════════════════════════╗' + colors.reset);
  console.log(colors.cyan + '║     ICU Alarm Fatigue Dashboard - CLI                      ║' + colors.reset);
  console.log(colors.cyan + '╚══════════════════════════════════════════════════════════════╝' + colors.reset);

  try {
    // 获取数据路径
    const dataPath = getDataPath();
    console.log(colors.dim + `\n数据文件: ${dataPath}` + colors.reset);

    // 加载并分析数据
    console.log(colors.dim + '正在分析数据...' + colors.reset);

    // 方式1：Node.js 直接计算
    const records = loadCsvDirectly(dataPath);
    console.log(colors.green + `✓ 加载 ${records.length} 条报警记录` + colors.reset);

    const result = computeFatigueIndexNode(records);

    // 打印结果
    printSummary(result);
    printBedRanking(result, 10);

    console.log('\n' + colors.green + '分析完成！' + colors.reset);

  } catch (error) {
    console.error(colors.red + '错误:' + error + colors.reset);
    process.exit(1);
  }
}

// 到处给其他模块用
export {
  loadCsvDirectly,
  computeFatigueIndexNode,
  printBedRanking,
  printSummary,
  runPythonAnalysis,
  getDataPath
};

// 如果直接运行
if (require.main === module) {
  main();
}