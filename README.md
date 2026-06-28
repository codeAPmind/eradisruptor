# eradisruptor

时代颠覆者扫描器（Era Disruptor Scanner）— 自动发现「高增长 + 亏损中 + 叙事驱动」型美股，并进行六维颠覆者评分。

## 安装

```bash
conda create -n eradisruptor python=3.11 -y
conda activate eradisruptor
pip install -r requirements.txt
cp config.example.py config.py   # Windows: copy config.example.py config.py
# 编辑 config.py，填入 FMP_API_KEY
```

## 运行

```bash
# 观察池模式（监控 WATCHLIST）
python scanner.py

# 自动发现新标的（每周 1-2 次）
python scanner.py --discover --no-merge --top 20 --json

# 发现 + 观察池合并
python scanner.py --discover --json
```

Windows PowerShell：

```powershell
$env:PYTHONIOENCODING='utf-8'
python scanner.py
```

## 配置

- `config.py` — API Key、代理（Clash 默认 `http://127.0.0.1:7890`）、观察池、筛选阈值
- 详细设计见 [DESIGN.md](DESIGN.md)

## 输出

报告生成在 `output/` 目录：

- `disruptor_report.md`
- `disruptor_ranking.csv`
- `disruptor_data.json`（加 `--json` 时）
