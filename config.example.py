"""
Era Disruptor Scanner — 配置文件模板
复制为 config.py 并填入你的 FMP API Key
"""

# ============================================================
# API & 网络
# ============================================================
FMP_API_KEY = "YOUR_FMP_API_KEY_HERE"

# 本地代理（Clash 默认 HTTP 端口 7890；V2RayN=10809；无代理时设为 None）
PROXY = "http://127.0.0.1:7890"
# PROXY = None

# FMP Starter 限制 300 calls/min，留 20% 余量
FMP_RATE_LIMIT_PER_MINUTE = 280

# ============================================================
# 第 1 级：板块遍历配置
# ============================================================
DISCOVERY_SECTORS = [
    ("Technology", None, ["AI", "科技"]),
    ("Healthcare", "Biotechnology", ["生物科技"]),
    ("Healthcare", "Drug Manufacturers - Specialty & Generic", ["医药"]),
    ("Healthcare", "Medical Devices", ["医疗器械"]),
    ("Industrials", "Aerospace & Defense", ["航天", "国防"]),
    ("Industrials", "Specialty Industrial Machinery", ["机器人", "自动化"]),
    ("Consumer Cyclical", "Auto Manufacturers", ["电动车"]),
    ("Utilities", None, ["新能源", "电力"]),
]

SCREENER_MARKET_CAP_MIN = 500_000_000
SCREENER_VOLUME_MIN = 100_000
SCREENER_SMALL_CAP_MIN = 100_000_000
SCREENER_SMALL_CAP_MAX = 500_000_000
SCREENER_SMALL_VOL_MIN = 500_000
SCREENER_EXCHANGES = "NASDAQ,NYSE,AMEX"
SCREENER_LIMIT = 500

QUICK_FILTER_MIN_PASS = 2
QUICK_FILTERS = {
    "revenue_yoy_min": 40,
    "revenue_qoq_min": 15,
    "gm_improving": True,
    "price_return_1y_min": 80,
    "volume_surge_min": 50,
    "loss_narrowing_min": 20,
}
QUICK_FILTER_DELAY_FMP = 0.35

DIMENSION_WEIGHTS = {
    "demand_explosion": 0.25,
    "price_volume_corise": 0.20,
    "loss_convergence": 0.20,
    "market_discovery": 0.15,
    "narrative_ignition": 0.10,
    "moat_embryo": 0.10,
}

THEME_HEAT = {
    "AI": 10, "大模型": 10, "AGI": 10,
    "算力": 10, "半导体": 9, "存储器": 9,
    "光通信": 9, "光模块": 8, "InP衬底": 9,
    "GPU": 9, "国产替代": 8, "推理芯片": 9,
    "硅光": 8, "光子芯片": 7,
    "C端应用": 8, "广告": 7, "AI应用": 8,
    "自动驾驶": 7, "芯片": 9,
    "人形机器人": 8, "具身智能": 8,
    "量子计算": 5, "航天": 6, "国防": 6,
    "商业航天": 5,
    "服务器": 8, "液冷": 8,
    "数据": 7, "社交": 6,
    "科技": 7,
    "生物科技": 7, "GLP-1": 8, "mRNA": 5, "医药": 6, "医疗器械": 6,
    "电动车": 6, "新能源": 5, "电力": 5,
    "机器人": 8, "自动化": 7,
    "SaaS": 6, "云计算": 8, "安全": 7,
}

INDUSTRY_THEME_MAP = {
    "Semiconductors": ["AI", "半导体", "芯片"],
    "Semiconductor Equipment & Materials": ["AI", "半导体", "芯片"],
    "Software - Infrastructure": ["AI", "云计算", "SaaS"],
    "Software - Application": ["AI", "SaaS", "AI应用"],
    "Communication Equipment": ["AI", "光通信", "光模块"],
    "Computer Hardware": ["AI", "服务器"],
    "Electronic Components": ["AI", "芯片"],
    "Scientific & Technical Instruments": ["AI", "芯片"],
    "Information Technology Services": ["AI", "SaaS"],
    "Solar": ["新能源", "光伏"],
    "Biotechnology": ["生物科技"],
    "Drug Manufacturers - Specialty & Generic": ["医药", "生物科技"],
    "Medical Devices": ["医疗器械"],
    "Aerospace & Defense": ["航天", "国防"],
    "Specialty Industrial Machinery": ["机器人", "自动化"],
    "Auto Manufacturers": ["电动车"],
    "Electrical Equipment & Parts": ["电力", "AI"],
}

WATCHLIST = {
    "AXTI": {
        "themes": ["AI", "光通信", "InP衬底"],
        "moat_score": 8,
        "moat_desc": "InP 衬底全球前三；积压 >$1 亿；长期供应协议",
        "lock_in": "晶圆衬底认证周期 12-18 个月",
        "ipo_date": None,
    },
}

DEFAULT_META = {
    "moat_score": 5,
    "moat_desc": "自动发现，待手动标注",
    "lock_in": "待评估",
    "ipo_date": None,
}

GRADE_THRESHOLDS = {"D-S": 80, "D-A": 65, "D-B": 50, "D-C": 0}
