# ICU Alarm Fatigue Dashboard

ICU 监护报警疲劳分析仪表板 —— 将 ICU 床位监护报警数据按床位、时间、报警级别分解，计算「报警疲劳指数」并生成时序热力图和 CLI 报表，帮助护士长快速识别「哪些床位在过度报警」，辅助调整报警阈值策略。

## 核心功能

- **报警疲劳指数**：基于 EWMA 控制图算法，计算每个床位的报警疲劳指数，识别过度报警热点
- **时序热力图**：床位 × 小时 报警频率热力图，直观展示报警分布模式
- **SPC 异常检测**：基于统计过程控制规则，自动检测超出控制限的床位
- **班次对比**：白班 vs 夜班 报警量与疲劳指数对比
- **CLI 彩色报表**：命令行工具，支持床位排名、时序热力图（ASCII）、报警类型分布
- **Web 大屏**：可视化仪表板，支持实时刷新、护士站大屏模式

## 技术架构

- **Python 核心引擎**：数据适配层 + EWMA 控制图引擎 + SPC 规则 + 报警疲劳指数计算
- **TypeScript/Node.js CLI**：彩色报表生成、数据导出、帮助文档
- **Express Web API**：RESTful 接口，桥接 Python 引擎与前端可视化
- **Chart.js 前端**：热力图、折线图、柱状图、环形图

## 目录结构

```
icu-alarm-fatigue-dashboard/
├── src/                    # Python 核心引擎
│   ├── data_loader.py      # 数据适配层
│   ├── ewma_engine.py       # EWMA 控制图引擎
│   ├── fatigue_engine.py    # 报警疲劳指数计算
│   ├── spc_rules.py         # SPC 检测规则
│   ├── cli.py              # Python CLI 入口
│   └── api_server.py       # FastAPI 服务（可选）
├── cli/                    # TypeScript CLI
│   ├── index.ts            # CLI 主入口
│   └── __tests__/          # Jest 测试
├── web/                    # Express Web 服务
│   ├── index.ts            # Web API 入口
│   ├── public/             # 静态资源
│   │   └── index.html      # 单页应用
│   └── __tests__/          # 测试
├── data/                   # 数据目录
│   └── icu_alarms_sample.csv  # 示例报警数据
├── tests/                  # Python pytest 测试
├── .gitignore
├── .env.example
├── requirements.txt
├── package.json
└── README.md

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |