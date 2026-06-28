"""
Era Disruptor Scanner — 自动发现管线（Discovery Pipeline）
三级漏斗：板块遍历 → 快筛 → 深度评分候选输出
"""

import sys
import time
from datetime import datetime

from client_fmp import FMPClient
from config import (
    FMP_API_KEY,
    DISCOVERY_SECTORS,
    SCREENER_MARKET_CAP_MIN, SCREENER_VOLUME_MIN,
    SCREENER_SMALL_CAP_MIN, SCREENER_SMALL_CAP_MAX, SCREENER_SMALL_VOL_MIN,
    SCREENER_EXCHANGES, SCREENER_LIMIT,
    QUICK_FILTER_MIN_PASS, QUICK_FILTERS,
    QUICK_FILTER_DELAY_FMP,
    INDUSTRY_THEME_MAP, DEFAULT_META, WATCHLIST,
)


def _safe(val, default=0.0):
    try:
        return float(val or 0)
    except (TypeError, ValueError):
        return default


# ============================================================
# 第 1 级：板块遍历（Sector Sweep）
# ============================================================
def stage1_sector_sweep(fmp: FMPClient) -> list:
    """
    调用 FMP Stock Screener，按板块拉取候选股票。
    返回: [{ticker, company_name, market_cap, sector, industry, themes}, ...]
    """
    print("=" * 60)
    print("📡 第 1 级：板块遍历")
    print("=" * 60)

    seen = set()
    candidates = []
    call_count = 0

    for sector, industry, themes in DISCOVERY_SECTORS:
        # 主扫描（中大市值）
        params = {
            "sector": sector,
            "exchange": SCREENER_EXCHANGES,
            "marketCapMoreThan": SCREENER_MARKET_CAP_MIN,
            "volumeMoreThan": SCREENER_VOLUME_MIN,
            "limit": SCREENER_LIMIT,
        }
        if industry:
            params["industry"] = industry

        label = f"{sector}" + (f" / {industry}" if industry else "")
        print(f"  🔍 扫描 {label} (市值 >${SCREENER_MARKET_CAP_MIN / 1e6:.0f}M) ...")
        data = fmp.stock_screener(**params)
        call_count += 1
        time.sleep(0.3)

        if data:
            for item in data:
                t = item.get("symbol", "")
                if t and t not in seen:
                    seen.add(t)
                    # 推断主题
                    ind = item.get("industry", "")
                    auto_themes = INDUSTRY_THEME_MAP.get(ind, themes[:])
                    candidates.append({
                        "ticker": t,
                        "company_name": item.get("companyName", ""),
                        "market_cap": item.get("marketCap", 0),
                        "sector": item.get("sector", ""),
                        "industry": ind,
                        "themes": auto_themes,
                        "exchange": item.get("exchangeShortName", ""),
                    })
            print(f"    → {len(data)} 只（累计 {len(candidates)}）")
        else:
            print(f"    → 无数据")

        # 小市值补充扫描（仅 Technology）
        if sector == "Technology" and not industry:
            params_small = {
                "sector": sector,
                "exchange": SCREENER_EXCHANGES,
                "marketCapMoreThan": SCREENER_SMALL_CAP_MIN,
                "marketCapLowerThan": SCREENER_SMALL_CAP_MAX,
                "volumeMoreThan": SCREENER_SMALL_VOL_MIN,
                "limit": 200,
            }
            print(f"  🔍 补充扫描 小市值科技股 ($100M-$500M, 高成交量) ...")
            data_small = fmp.stock_screener(**params_small)
            call_count += 1
            time.sleep(0.3)

            if data_small:
                added = 0
                for item in data_small:
                    t = item.get("symbol", "")
                    if t and t not in seen:
                        seen.add(t)
                        ind = item.get("industry", "")
                        candidates.append({
                            "ticker": t,
                            "company_name": item.get("companyName", ""),
                            "market_cap": item.get("marketCap", 0),
                            "sector": item.get("sector", ""),
                            "industry": ind,
                            "themes": INDUSTRY_THEME_MAP.get(ind, ["科技"]),
                            "exchange": item.get("exchangeShortName", ""),
                        })
                        added += 1
                print(f"    → 新增 {added} 只（累计 {len(candidates)}）")

    print()
    print(f"  ✅ 第 1 级完成：{len(candidates)} 只候选 | {call_count} 次 API 调用")
    print()
    return candidates


# ============================================================
# 第 2 级：快筛（Quick Filter）
# ============================================================
def stage2_quick_filter(candidates: list, fmp: FMPClient) -> list:
    """
    对候选股票做最小数据拉取，快速筛选。
    返回通过快筛的标的列表（含初步财务数据）。
    """
    print("=" * 60)
    print("⚡ 第 2 级：快筛")
    print(f"   待筛: {len(candidates)} 只 | 条件: 满足 {QUICK_FILTER_MIN_PASS}/{len(QUICK_FILTERS)} 个")
    print("=" * 60)

    passed = []
    fmp_calls = 0

    for i, c in enumerate(candidates):
        ticker = c["ticker"]
        if (i + 1) % 50 == 0 or i == 0:
            print(f"  进度: {i + 1}/{len(candidates)} ...")

        # --- FMP: 拉最近 5 个季度利润表 ---
        income = fmp.income_q(ticker, 5)
        fmp_calls += 1
        time.sleep(QUICK_FILTER_DELAY_FMP)

        if not income or len(income) < 2:
            continue

        # 计算快筛指标
        filters_passed = 0
        filter_details = {}

        # F1: 收入 YoY
        if len(income) >= 5:
            rev_curr = _safe(income[0].get("revenue"))
            rev_yago = _safe(income[4].get("revenue"))
            if rev_yago > 0:
                yoy = (rev_curr - rev_yago) / abs(rev_yago) * 100
                if yoy > QUICK_FILTERS["revenue_yoy_min"]:
                    filters_passed += 1
                    filter_details["rev_yoy"] = f"{yoy:.0f}%"

        # F2: 收入 QoQ
        rev_curr = _safe(income[0].get("revenue"))
        rev_prev = _safe(income[1].get("revenue"))
        if rev_prev > 0:
            qoq = (rev_curr - rev_prev) / abs(rev_prev) * 100
            if qoq > QUICK_FILTERS["revenue_qoq_min"]:
                filters_passed += 1
                filter_details["rev_qoq"] = f"{qoq:.0f}%"

        # F3: 毛利率改善
        def _gm(q):
            r, cost = _safe(q.get("revenue")), _safe(q.get("costOfRevenue"))
            return (r - cost) / r * 100 if r > 0 else 0

        gm_curr = _gm(income[0])
        gm_prev = _gm(income[1])
        if gm_curr > gm_prev and QUICK_FILTERS["gm_improving"]:
            filters_passed += 1
            filter_details["gm_improving"] = f"{gm_prev:.0f}→{gm_curr:.0f}%"

        # F6: 亏损收窄
        if len(income) >= 5:
            ni_curr = _safe(income[0].get("netIncome"))
            ni_yago = _safe(income[4].get("netIncome"))
            if ni_yago < 0 and ni_curr < 0:
                narrowing = (abs(ni_yago) - abs(ni_curr)) / abs(ni_yago) * 100
                if narrowing > QUICK_FILTERS["loss_narrowing_min"]:
                    filters_passed += 1
                    filter_details["loss_narrow"] = f"{narrowing:.0f}%"
            elif ni_curr >= 0 and ni_yago < 0:
                filters_passed += 1
                filter_details["loss_narrow"] = "转盈"

        # --- FMP 行情：涨幅 + 成交量 ---
        try:
            market = fmp.market_data(ticker)
            fmp_calls += 4  # quote + price_change + historical + 可能 profile

            ret_1y = market.get("return_1y", 0)
            vol_surge = market.get("volume_trend", 0)

            if ret_1y > QUICK_FILTERS["price_return_1y_min"]:
                filters_passed += 1
                filter_details["ret_1y"] = f"{ret_1y:.0f}%"

            if vol_surge > QUICK_FILTERS["volume_surge_min"]:
                filters_passed += 1
                filter_details["vol_surge"] = f"{vol_surge:.0f}%"

            c["market_cache"] = {
                "return_1y": ret_1y,
                "volume_trend": vol_surge,
                "market_cap": market.get("market_cap", c.get("market_cap", 0)),
                "current_price": market.get("current_price", 0),
                "sector": market.get("sector", ""),
                "industry": market.get("industry", ""),
            }
        except Exception:
            c["market_cache"] = None

        time.sleep(QUICK_FILTER_DELAY_FMP)

        # --- 判定 ---
        if filters_passed >= QUICK_FILTER_MIN_PASS:
            c["filters_passed"] = filters_passed
            c["filter_details"] = filter_details
            c["income_cache"] = income  # 缓存，第 3 级可复用
            passed.append(c)

    print()
    print(f"  ✅ 第 2 级完成：{len(passed)}/{len(candidates)} 只通过")
    print(f"     FMP 调用: {fmp_calls}")
    print()

    # 按通过条件数降序 + 涨幅降序排列
    passed.sort(key=lambda x: (
        x.get("filters_passed", 0),
        x.get("filter_details", {}).get("ret_1y", "0%").rstrip("%")
    ), reverse=True)

    # 打印通过的标的
    if passed:
        print(f"  通过快筛的标的:")
        for p in passed[:30]:  # 显示前 30 只
            fd = p.get("filter_details", {})
            fd_str = " | ".join(f"{k}={v}" for k, v in fd.items())
            print(f"    {p['ticker']:<8} [{p['filters_passed']}条] {fd_str}")
        if len(passed) > 30:
            print(f"    ... 及其他 {len(passed) - 30} 只")
        print()

    return passed


# ============================================================
# 第 2→3 级：准备深度评分数据
# ============================================================
def prepare_for_scoring(passed_candidates: list) -> dict:
    """
    将通过快筛的候选转换为深度评分所需的格式。
    与 WATCHLIST 合并（WATCHLIST 的 moat 标注优先）。

    返回: {ticker: meta_dict, ...}
    """
    scan_targets = {}

    for c in passed_candidates:
        ticker = c["ticker"]

        # 如果在 WATCHLIST 中，使用手动标注的 meta
        if ticker in WATCHLIST:
            meta = WATCHLIST[ticker].copy()
            # 但保留自动发现的信息作为补充
            meta.setdefault("auto_discovered", True)
            meta.setdefault("filters_passed", c.get("filters_passed", 0))
            meta.setdefault("filter_details", c.get("filter_details", {}))
        else:
            # 自动发现的标的，使用默认 meta + 推断的主题
            meta = DEFAULT_META.copy()
            meta["themes"] = c.get("themes", ["科技"])
            meta["auto_discovered"] = True
            meta["company_name"] = c.get("company_name", "")
            meta["industry"] = c.get("industry", "")
            meta["filters_passed"] = c.get("filters_passed", 0)
            meta["filter_details"] = c.get("filter_details", {})

        # 附带缓存数据（减少重复 API 调用）
        meta["_income_cache"] = c.get("income_cache")
        meta["_market_cache"] = c.get("market_cache")

        scan_targets[ticker] = meta

    return scan_targets


# ============================================================
# 完整发现管线
# ============================================================
def run_discovery_pipeline(merge_watchlist: bool = True) -> dict:
    """
    执行完整的三级发现管线（第 1+2 级）。
    返回准备好的深度评分目标列表。

    第 3 级（深度评分）由 scanner.py 调用 scoring.py 完成。
    """
    start = datetime.now()
    fmp = FMPClient(FMP_API_KEY)

    # 第 1 级
    candidates = stage1_sector_sweep(fmp)

    if not candidates:
        print("⚠️  第 1 级未找到任何候选，请检查 API Key 和网络设置。")
        return {}

    # 第 2 级
    passed = stage2_quick_filter(candidates, fmp)

    if not passed:
        print("⚠️  第 2 级无标的通过快筛。")
        if merge_watchlist:
            print("    将仅使用 WATCHLIST 中的标的。")
            return {t: m.copy() for t, m in WATCHLIST.items()}
        return {}

    # 准备第 3 级
    targets = prepare_for_scoring(passed)

    # 合并 WATCHLIST 中未被自动发现的标的
    if merge_watchlist:
        for ticker, meta in WATCHLIST.items():
            if ticker not in targets:
                targets[ticker] = meta.copy()
                targets[ticker]["auto_discovered"] = False

    elapsed = (datetime.now() - start).total_seconds()

    print("=" * 60)
    print(f"🏁 发现管线完成")
    print(f"   候选: {len(candidates)} → 快筛通过: {len(passed)} → 评分目标: {len(targets)}")
    print(f"   耗时: {elapsed:.0f} 秒")
    print("=" * 60)
    print()

    return targets
