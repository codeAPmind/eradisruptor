#!/usr/bin/env python3
"""
时代颠覆者扫描器（Era Disruptor Scanner）v2.0
=============================================
支持两种运行模式：
  1. 观察池模式（默认）：仅扫描 config.py 中的 WATCHLIST
  2. 自动发现模式：从全市场自动发现 + 深度评分

使用方法:
    python scanner.py                          # 观察池模式
    python scanner.py --discover               # 自动发现（发现 + 观察池合并）
    python scanner.py --discover --no-merge     # 仅自动发现，不合并观察池
    python scanner.py --tickers AXTI POET       # 指定股票
    python scanner.py --json --output ./reports # 输出选项
"""

import argparse
import os
import sys
import json
import csv
import time
from datetime import datetime

from client_fmp import FMPClient
from config import (
    FMP_API_KEY, WATCHLIST, DIMENSION_WEIGHTS,
    DEFAULT_META, INDUSTRY_THEME_MAP,
)
from scoring import (
    score_demand_explosion,
    score_price_volume_corise,
    score_loss_convergence,
    score_market_discovery,
    score_narrative_ignition,
    score_moat_embryo,
    detect_overheat_signals,
    compute_disruptor_composite,
)

DIMENSION_NAMES = {
    "demand_explosion": "需求爆发",
    "price_volume_corise": "量价齐升",
    "loss_convergence": "亏损收敛",
    "market_discovery": "市场发现",
    "narrative_ignition": "叙事爆发",
    "moat_embryo": "护城河胚胎",
}
GRADE_EMOJI = {"D-S": "🚀", "D-A": "⚡", "D-B": "📡", "D-C": "💤"}


# ============================================================
# 数据采集
# ============================================================
def fetch_all(ticker, meta, fmp, use_cache=True):
    """
    采集单只股票所有数据。
    如果 meta 中有缓存（来自 discovery 管线），优先使用缓存。
    """
    print(f"  📡 {ticker} ...", end="", flush=True)

    # 行情数据（FMP）：优先用 discovery 缓存
    market_cache = None
    if use_cache:
        market_cache = meta.get("_market_cache") or meta.get("_yahoo_cache")
    if market_cache:
        market = market_cache
        print(" [行情 ✓cache]", end="")
    else:
        market = fmp.market_data(ticker)
        print(" [行情 ✓fetch]", end="")

    # FMP 数据：利润表可能有缓存
    income_cache = meta.get("_income_cache") if use_cache else None
    if income_cache and len(income_cache) >= 5:
        iq = income_cache
        # 但可能需要补充到 8 个季度
        if len(iq) < 8:
            iq_full = fmp.income_q(ticker, 8)
            time.sleep(0.35)
            if iq_full and len(iq_full) > len(iq):
                iq = iq_full
        print(" [Income ✓cache]", end="")
    else:
        iq = fmp.income_q(ticker, 8)
        time.sleep(0.35)
        print(" [Income ✓fetch]", end="")

    # 其余数据无缓存，直接拉取
    cfq = fmp.cashflow_q(ticker)
    time.sleep(0.35)
    bq = fmp.balance_q(ticker)
    time.sleep(0.35)
    surp = fmp.surprises(ticker)
    time.sleep(0.35)
    gr = fmp.grades(ticker)
    time.sleep(0.35)

    print(" ✓")

    return {
        "ticker": ticker,
        "meta": meta,
        "market": market,
        "income_q": iq,
        "cashflow_q": cfq,
        "balance_q": bq,
        "surprises": surp,
        "grades": gr,
    }


# ============================================================
# 评分
# ============================================================
def scan_single(ticker, meta, fmp):
    data = fetch_all(ticker, meta, fmp)

    dims = {
        "demand_explosion": score_demand_explosion(data),
        "price_volume_corise": score_price_volume_corise(data),
        "loss_convergence": score_loss_convergence(data),
        "market_discovery": score_market_discovery(data),
        "narrative_ignition": score_narrative_ignition(data),
        "moat_embryo": score_moat_embryo(data),
    }

    composite = compute_disruptor_composite(dims, DIMENSION_WEIGHTS)
    signals = detect_overheat_signals(data)

    return {
        "ticker": ticker,
        "meta": {k: v for k, v in meta.items() if not k.startswith("_")},
        "dimensions": dims,
        "composite": composite,
        "signals": signals,
    }


# ============================================================
# 报告生成
# ============================================================
def generate_report(results, output_dir):
    results = sorted(results, key=lambda x: x["composite"]["total"], reverse=True)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    # 统计来源
    auto_count = sum(1 for r in results if r.get("meta", {}).get("auto_discovered"))
    manual_count = len(results) - auto_count

    lines = [
        "# 时代颠覆者扫描报告",
        "",
        f"生成时间: {now} | 标的: {len(results)} 只（自动发现 {auto_count} + 观察池 {manual_count}）",
        "",
        "## 综合排名",
        "",
        "| # | 股票 | 等级 | 总分 | 需求 | 量价 | 亏损 | 发现 | 叙事 | 护城河 | 来源 | 过热 |",
        "|---|------|------|------|------|------|------|------|------|--------|------|------|",
    ]

    for i, r in enumerate(results, 1):
        c = r["composite"]
        bd = c["breakdown"]
        sig = r.get("signals", {})
        red_n = len(sig.get("red", []))
        yel_n = len(sig.get("yellow", []))
        sig_str = f"🔴×{red_n}" if red_n else (f"🟡×{yel_n}" if yel_n else "✅")
        source = "🔍" if r.get("meta", {}).get("auto_discovered") else "📋"

        lines.append(
            f"| {i} | **{r['ticker']}** | {GRADE_EMOJI.get(c['grade'], '')} {c['grade']} | {c['total']:.1f} "
            f"| {bd['demand_explosion']['raw']:.0f} "
            f"| {bd['price_volume_corise']['raw']:.0f} "
            f"| {bd['loss_convergence']['raw']:.0f} "
            f"| {bd['market_discovery']['raw']:.0f} "
            f"| {bd['narrative_ignition']['raw']:.0f} "
            f"| {bd['moat_embryo']['raw']:.0f} "
            f"| {source} | {sig_str} |"
        )

    lines.append("")
    lines.append("来源: 🔍 = 自动发现 | 📋 = 观察池")
    lines.append("")

    # D-S / D-A 详细分析
    top = [r for r in results if r["composite"]["grade"] in ("D-S", "D-A")]
    if top:
        lines += ["---", "", "## D-S / D-A 级详细分析", ""]
        for r in top:
            c = r["composite"]
            dims = r["dimensions"]
            sig = r.get("signals", {})
            meta = r.get("meta", {})
            source_tag = "[自动发现]" if meta.get("auto_discovered") else "[观察池]"

            lines.append(f"### {GRADE_EMOJI.get(c['grade'], '')} {r['ticker']} — {c['grade']}（{c['total']:.1f}）{source_tag}")
            lines.append("")

            if meta.get("company_name"):
                lines.append(f"公司: {meta['company_name']}")
            if meta.get("industry"):
                lines.append(f"行业: {meta['industry']}")
            lines.append(f"护城河: {meta.get('moat_desc', 'N/A')}")
            lines.append(f"客户锁定: {meta.get('lock_in', 'N/A')}")
            if meta.get("filter_details"):
                fd = meta["filter_details"]
                lines.append(f"快筛命中: {' | '.join(f'{k}={v}' for k, v in fd.items())}")
            lines.append("")

            for dk, dn in DIMENSION_NAMES.items():
                dd = dims.get(dk, {})
                sc = dd.get("score", 0)
                bar = "█" * int(sc / 5) + "░" * (20 - int(sc / 5))
                lines.append(f"**{dn}** [{sc:.0f}/100] `{bar}`")
                lines.append("")
                for k, v in dd.get("details", {}).items():
                    lines.append(f"- {k}: {v}")
                lines.append("")

            if sig.get("red") or sig.get("yellow"):
                lines.append("**过热预警:**")
                for s in sig.get("red", []):
                    lines.append(f"- 🔴 {s}")
                for s in sig.get("yellow", []):
                    lines.append(f"- 🟡 {s}")
            else:
                lines.append("**过热预警:** ✅ 无异常")
            lines += ["", "---", ""]

    # 过热汇总
    lines += ["## 过热信号汇总", ""]
    has_any = False
    for r in results:
        sig = r.get("signals", {})
        if sig.get("red") or sig.get("yellow"):
            has_any = True
            lines.append(f"### {r['ticker']}")
            for s in sig.get("red", []):
                lines.append(f"- 🔴 {s}")
            for s in sig.get("yellow", []):
                lines.append(f"- 🟡 {s}")
            lines.append("")
    if not has_any:
        lines.append("无过热信号。")

    lines += [
        "", "---", "",
        "## 方法论",
        "",
        "本报告使用**颠覆者六维模型**，专为高增长亏损型公司设计。",
        "`总分 = 需求×0.25 + 量价×0.20 + 亏损×0.20 + 发现×0.15 + 叙事×0.10 + 护城河×0.10`",
        "",
        "⚠️ 颠覆者标的波动极大，本报告不构成投资建议。",
    ]

    path = os.path.join(output_dir, "disruptor_report.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    # CSV
    csv_path = os.path.join(output_dir, "disruptor_ranking.csv")
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Rank", "Ticker", "Grade", "Total", "Demand", "PriceVol",
                     "LossConv", "Discovery", "Narrative", "Moat",
                     "Source", "Yellow", "Red"])
        for i, r in enumerate(results, 1):
            c = r["composite"]
            bd = c["breakdown"]
            sig = r.get("signals", {})
            source = "auto" if r.get("meta", {}).get("auto_discovered") else "watchlist"
            w.writerow([i, r["ticker"], c["grade"], c["total"],
                        bd["demand_explosion"]["raw"], bd["price_volume_corise"]["raw"],
                        bd["loss_convergence"]["raw"], bd["market_discovery"]["raw"],
                        bd["narrative_ignition"]["raw"], bd["moat_embryo"]["raw"],
                        source, len(sig.get("yellow", [])), len(sig.get("red", []))])

    return path, csv_path


# ============================================================
# Main
# ============================================================
def main():
    parser = argparse.ArgumentParser(
        description="时代颠覆者扫描器 Era Disruptor Scanner v2.0")
    parser.add_argument("--discover", action="store_true",
                        help="启用自动发现模式（全市场三级漏斗）")
    parser.add_argument("--no-merge", action="store_true",
                        help="自动发现模式下不合并 WATCHLIST")
    parser.add_argument("--tickers", nargs="+",
                        help="指定股票代码")
    parser.add_argument("--fmp-key", default=None)
    parser.add_argument("--output", default="./output")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--top", type=int, default=None,
                        help="第 3 级仅评分前 N 只（控制 API 用量）")
    args = parser.parse_args()

    api_key = args.fmp_key or FMP_API_KEY
    if not api_key or api_key == "YOUR_FMP_API_KEY_HERE":
        print("⚠️  请配置 FMP API Key")
        sys.exit(1)

    fmp = FMPClient(api_key)
    os.makedirs(args.output, exist_ok=True)

    # ---- 确定扫描目标 ----
    if args.discover:
        # 自动发现模式
        from discovery import run_discovery_pipeline
        merge = not args.no_merge
        scan_list = run_discovery_pipeline(merge_watchlist=merge)
    elif args.tickers:
        # 指定股票模式
        scan_list = {}
        for t in args.tickers:
            if t in WATCHLIST:
                scan_list[t] = WATCHLIST[t]
            else:
                meta = DEFAULT_META.copy()
                meta["themes"] = ["未分类"]
                scan_list[t] = meta
    else:
        # 观察池模式
        scan_list = {t: m.copy() for t, m in WATCHLIST.items()}

    if not scan_list:
        print("无扫描目标。")
        sys.exit(1)

    # 可选：限制第 3 级评分数量
    if args.top and len(scan_list) > args.top:
        # 按 filters_passed 降序取前 N
        items = sorted(scan_list.items(),
                       key=lambda x: x[1].get("filters_passed", 0), reverse=True)
        scan_list = dict(items[:args.top])
        print(f"  📌 限制评分前 {args.top} 只")

    # ---- 第 3 级：深度评分 ----
    print()
    print("=" * 60)
    print("🔭 第 3 级：深度评分")
    print(f"📅 {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"📋 待评分: {len(scan_list)} 只")
    print("=" * 60)
    print()

    results = []
    for i, (ticker, meta) in enumerate(scan_list.items(), 1):
        themes = meta.get("themes", [])
        source = "🔍发现" if meta.get("auto_discovered") else "📋观察池"
        print(f"[{i}/{len(scan_list)}] {ticker} ({', '.join(themes)}) [{source}]")
        try:
            r = scan_single(ticker, meta, fmp)
            g = r["composite"]["grade"]
            t = r["composite"]["total"]
            e = GRADE_EMOJI.get(g, "")
            print(f"  → {e} {g} | 总分: {t:.1f}")
            for s in r["signals"].get("red", []):
                print(f"  🔴 {s}")
            for s in r["signals"].get("yellow", []):
                print(f"  🟡 {s}")
            results.append(r)
        except Exception as ex:
            print(f"  ❌ {ex}")
        print()

    if not results:
        print("无有效结果。")
        sys.exit(1)

    results.sort(key=lambda x: x["composite"]["total"], reverse=True)

    # ---- 生成报告 ----
    print("=" * 60)
    print("📝 生成报告 ...")
    rpt, csv_p = generate_report(results, args.output)
    print(f"  ✅ 报告: {rpt}")
    print(f"  ✅ CSV:  {csv_p}")

    if args.json:
        jp = os.path.join(args.output, "disruptor_data.json")
        with open(jp, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2, default=str)
        print(f"  ✅ JSON: {jp}")

    # ---- 摘要 ----
    print()
    print("=" * 60)
    print("📊 结果摘要")
    print("=" * 60)
    print()
    print(f"{'#':<3} {'股票':<10} {'等级':<6} {'总分':<7} {'来源':<6} {'主题'}")
    print("-" * 65)
    for i, r in enumerate(results[:20], 1):
        c = r["composite"]
        e = GRADE_EMOJI.get(c["grade"], "")
        ts = ", ".join(r["meta"].get("themes", []))[:25]
        src = "🔍" if r["meta"].get("auto_discovered") else "📋"
        print(f"{i:<3} {r['ticker']:<10} {e}{c['grade']:<5} {c['total']:<7.1f} {src:<5} {ts}")

    ds = sum(1 for r in results if r["composite"]["grade"] == "D-S")
    da = sum(1 for r in results if r["composite"]["grade"] == "D-A")
    auto = sum(1 for r in results if r.get("meta", {}).get("auto_discovered"))
    print()
    print(f"🚀 D-S: {ds} | ⚡ D-A: {da} | 共 {len(results)} 只（自动发现 {auto}）")
    print(f"📡 FMP API 调用: {fmp.call_count}")
    print()
    print("⚠️  颠覆者标的波动极大，本扫描不构成投资建议。")


if __name__ == "__main__":
    main()
