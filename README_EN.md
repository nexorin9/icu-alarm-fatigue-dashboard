# ICU Alarm Fatigue Dashboard

ICU Monitor Alarm Fatigue Analysis Dashboard — decomposes ICU bed monitor alarm data by bed, time, and alarm level, calculates the "Alarm Fatigue Index," and generates time-series heatmaps and CLI reports to help head nurses quickly identify "which beds are over-alarming," assisting in alarm threshold strategy adjustments.

## Core Features

- **Alarm Fatigue Index**: Based on EWMA control chart algorithm, calculates the alarm fatigue index for each bed to identify over-alarming hotspots
- **Time-Series Heatmap**: Bed × Hour alarm frequency heatmap for intuitive visualization of alarm distribution patterns
- **SPC Anomaly Detection**: Automatically detects beds exceeding control limits based on Statistical Process Control rules
- **Shift Comparison**: Day shift vs. night shift alarm volume and fatigue index comparison
- **CLI Color Reports**: Command-line tool supporting bed rankings, time-series heatmaps (ASCII), and alarm type distribution
- **Web Dashboard**: Visual dashboard with real-time refresh and nurse station large display mode

## Technical Architecture

- **Python Core Engine**: Data adapter layer + EWMA control chart engine + SPC rules + Alarm fatigue index calculation
- **TypeScript/Node.js CLI**: Color report generation, data export, help documentation
- **Express Web API**: RESTful interface bridging Python engine and frontend visualization
- **Chart.js Frontend**: Heatmaps, line charts, bar charts, donut charts

## Directory Structure

```
icu-alarm-fatigue-dashboard/
├── src/                    # Python core engine
│   ├── data_loader.py      # Data adapter layer
│   ├── ewma_engine.py       # EWMA control chart engine
│   ├── fatigue_engine.py    # Alarm fatigue index calculation
│   ├── spc_rules.py         # SPC detection rules
│   ├── cli.py              # Python CLI entry point
│   └── api_server.py       # FastAPI server (optional)
├── cli/                    # TypeScript CLI
│   ├── index.ts            # CLI main entry
│   └── __tests__/          # Jest tests
├── web/                    # Express Web service
│   ├── index.ts            # Web API entry
│   ├── public/             # Static resources
│   │   └── index.html      # Single page application
│   └── __tests__/          # Tests
├── data/                   # Data directory
│   └── icu_alarms_sample.csv  # Sample alarm data
├── tests/                  # Python pytest tests
├── .gitignore
├── .env.example
├── requirements.txt
├── package.json
└── README.md

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
