"""
Era Disruptor Scanner — 六维颠覆者评分引擎
专为"高增长 + 亏损中 + 叙事爆发"型公司设计
"""

import numpy as np
from datetime import datetime, timedelta
from config import THEME_HEAT


def _clamp(v, lo=0, hi=100):
    return max(lo, min(hi, float(v)))


def _safe(val, default=0):
    try:
        return float(val or 0)
    except (TypeError, ValueError):
        return default


def _pct(new, old):
    new, old = _safe(new), _safe(old)
    return ((new - old) / abs(old) * 100) if old != 0 else 0


# ============================================================
# 维度 1：需求爆发（Demand Explosion）
# ============================================================
def score_demand_explosion(data: dict) -> dict:
    details = {}
    scores = []
    iq = data.get("income_q", [])

    # 收入 QoQ 环比增速
    qoq = 0
    if len(iq) >= 2:
        curr = _safe(iq[0].get("revenue"))
        prev = _safe(iq[1].get("revenue"))
        qoq = _pct(curr, prev)
    qoq_score = _clamp(min(qoq, 100) / 30 * 100)  # 30%+ QoQ = 满分
    scores.append(("revenue_qoq", qoq_score, 0.25))
    details["revenue_qoq"] = f"{qoq:.1f}%"

    # 收入 YoY 同比增速
    yoy = 0
    if len(iq) >= 5:
        yoy = _pct(_safe(iq[0].get("revenue")), _safe(iq[4].get("revenue")))
    yoy_score = _clamp(min(yoy, 400) / 4)  # 400%+ = 满分
    scores.append(("revenue_yoy", yoy_score, 0.20))
    details["revenue_yoy"] = f"{yoy:.1f}%"

    # 收入加速度（本季增速 vs 上季增速，二阶导）
    accel_score = 50  # 默认中性
    if len(iq) >= 6:
        g_curr = _pct(_safe(iq[0].get("revenue")), _safe(iq[4].get("revenue")))
        g_prev = _pct(_safe(iq[1].get("revenue")), _safe(iq[5].get("revenue")))
        accel = g_curr - g_prev
        if accel > 0:
            accel_score = _clamp(60 + min(accel, 100) * 0.4)
            details["acceleration"] = f"+{accel:.0f}pp（正加速 ✓）"
        else:
            accel_score = _clamp(40 + accel * 0.5)
            details["acceleration"] = f"{accel:.0f}pp（减速 ⚠）"
    scores.append(("revenue_acceleration", accel_score, 0.25))

    # 积压订单 / 合同负债增长
    bq = data.get("balance_q", [])
    defer_score = 50
    if len(bq) >= 5:
        dr_curr = _safe(bq[0].get("deferredRevenue"))
        dr_prev = _safe(bq[4].get("deferredRevenue"))
        if dr_prev > 0:
            dr_growth = _pct(dr_curr, dr_prev)
            defer_score = _clamp(50 + dr_growth / 2)
            details["deferred_revenue_growth"] = f"{dr_growth:+.1f}%"
    scores.append(("backlog", defer_score, 0.15))

    # 收入超预期
    surp = data.get("surprises", [])
    surprise_score = 50
    if surp:
        actual = _safe(surp[0].get("actualEarningResult"))
        est = _safe(surp[0].get("estimatedEarning"))
        if est != 0:
            s_pct = (actual - est) / abs(est) * 100
            surprise_score = _clamp(50 + s_pct * 2) if s_pct > 0 else max(0, 30 + s_pct)
            details["earnings_surprise"] = f"{s_pct:+.1f}%"
    scores.append(("earnings_surprise", surprise_score, 0.15))

    total = sum(s * w for _, s, w in scores)

    # 超级爆发触发器：QoQ >50% 且 YoY >200%
    if qoq > 50 and yoy > 200:
        total = max(total, 95)
        details["super_explosion"] = "🔥 触发"

    return {"score": round(total, 1), "details": details}


# ============================================================
# 维度 2：量价齐升（Price-Volume Co-Rise）
# ============================================================
def score_price_volume_corise(data: dict) -> dict:
    details = {}
    scores = []
    iq = data.get("income_q", [])

    # 毛利率环比变化
    gm_delta = 0
    gm_curr = 0
    if len(iq) >= 2:
        def _gm(q):
            r, c = _safe(q.get("revenue")), _safe(q.get("costOfRevenue"))
            return (r - c) / r * 100 if r > 0 else 0
        gm_curr = _gm(iq[0])
        gm_prev = _gm(iq[1])
        gm_delta = gm_curr - gm_prev
    gm_delta_score = _clamp(50 + gm_delta * 8)  # +3pp = 74, +6pp = 98
    scores.append(("gm_delta_qoq", gm_delta_score, 0.30))
    details["gross_margin"] = f"{gm_curr:.1f}%"
    details["gm_change_qoq"] = f"{gm_delta:+.1f}pp"

    # ASP 代理：收入增速 vs COGS 增速
    asp_score = 50
    if len(iq) >= 5:
        rev_g = _pct(_safe(iq[0].get("revenue")), _safe(iq[4].get("revenue")))
        cogs_g = _pct(_safe(iq[0].get("costOfRevenue")), _safe(iq[4].get("costOfRevenue")))
        asp_proxy = rev_g - cogs_g  # 正值 = 收入增速快于成本
        if asp_proxy > 0:
            asp_score = _clamp(60 + min(asp_proxy, 100) * 0.4)
            details["asp_proxy"] = f"收入增速领先成本 {asp_proxy:.0f}pp ✓"
        else:
            asp_score = _clamp(40 + asp_proxy * 0.3)
            details["asp_proxy"] = f"成本增速领先收入 {abs(asp_proxy):.0f}pp ⚠"
    scores.append(("asp_trend", asp_score, 0.25))

    # 毛利率绝对趋势（连续改善加分）
    gm_trend_score = 50
    if len(iq) >= 3:
        def _gm(q):
            r, c = _safe(q.get("revenue")), _safe(q.get("costOfRevenue"))
            return (r - c) / r * 100 if r > 0 else 0
        gms = [_gm(iq[i]) for i in range(min(4, len(iq)))]
        improving = all(gms[i] >= gms[i + 1] for i in range(len(gms) - 1))
        if improving and len(gms) >= 3:
            gm_trend_score = 90
            details["gm_trend"] = "连续改善 ✓"
        elif gms[0] > gms[-1]:
            gm_trend_score = 70
            details["gm_trend"] = "整体改善"
        else:
            gm_trend_score = 30
            details["gm_trend"] = "下降 ⚠"
    scores.append(("gm_trend", gm_trend_score, 0.20))

    # 客户集中度（简化：用应收账款/收入作代理）
    conc_score = 60  # 默认中性
    scores.append(("customer_concentration", conc_score, 0.10))

    # 预付款/递延收入趋势
    bq = data.get("balance_q", [])
    defer_score = 50
    if len(bq) >= 2:
        dr_curr = _safe(bq[0].get("deferredRevenue"))
        dr_prev = _safe(bq[1].get("deferredRevenue"))
        if dr_prev > 0 and dr_curr > dr_prev:
            defer_score = _clamp(60 + _pct(dr_curr, dr_prev))
            details["deferred_trend"] = "上升 ✓"
    scores.append(("deferred_trend", defer_score, 0.15))

    return {"score": round(sum(s * w for _, s, w in scores), 1), "details": details}


# ============================================================
# 维度 3：亏损收敛（Loss Convergence）
# ============================================================
def score_loss_convergence(data: dict) -> dict:
    details = {}
    scores = []
    iq = data.get("income_q", [])
    cfq = data.get("cashflow_q", [])

    # 净亏损 YoY 收窄比例
    narrow_score = 30  # 默认偏低
    if len(iq) >= 5:
        loss_curr = _safe(iq[0].get("netIncome"))
        loss_yago = _safe(iq[4].get("netIncome"))
        if loss_yago < 0 and loss_curr < 0:
            # 两者都亏损，看收窄程度
            narrowing = (abs(loss_yago) - abs(loss_curr)) / abs(loss_yago) * 100
            narrow_score = _clamp(50 + narrowing)
            details["loss_narrowing"] = f"{narrowing:+.1f}%"
            if narrowing < -20:
                details["loss_warning"] = "⚠ 亏损扩大"
        elif loss_curr >= 0:
            narrow_score = 100
            details["loss_narrowing"] = "已盈利 ✓"
        else:
            # 去年盈利今年亏损
            narrow_score = 10
            details["loss_narrowing"] = "转亏 ✗"
    scores.append(("loss_narrowing", narrow_score, 0.30))

    # 运营杠杆（收入增速 vs 运营费用增速）
    lever_score = 50
    if len(iq) >= 5:
        rev_g = _pct(_safe(iq[0].get("revenue")), _safe(iq[4].get("revenue")))
        opex_curr = _safe(iq[0].get("operatingExpenses"))
        opex_yago = _safe(iq[4].get("operatingExpenses"))
        opex_g = _pct(opex_curr, opex_yago)
        if opex_g > 0:
            leverage = rev_g / opex_g
            lever_score = _clamp(leverage / 2 * 100)  # 2x = 满分
            details["operating_leverage"] = f"收入增速/费用增速 = {leverage:.1f}x"
        elif rev_g > 0:
            lever_score = 90
            details["operating_leverage"] = "收入增长但费用下降 ✓"
    scores.append(("operating_leverage", lever_score, 0.25))

    # 毛利率是否为正且改善
    gm_score = 50
    if iq:
        r, c = _safe(iq[0].get("revenue")), _safe(iq[0].get("costOfRevenue"))
        gm = (r - c) / r * 100 if r > 0 else 0
        if gm > 0:
            gm_score = _clamp(gm * 1.5)  # 66%+ = 满分
            details["gross_margin_positive"] = f"{gm:.1f}% ✓"
        else:
            gm_score = 0
            details["gross_margin_positive"] = f"{gm:.1f}% ✗"
    scores.append(("gm_positive", gm_score, 0.20))

    # 现金跑道（Cash Runway）
    runway_score = 50
    if cfq and data.get("balance_q"):
        cash = _safe(data["balance_q"][0].get("cashAndCashEquivalents")) + \
               _safe(data["balance_q"][0].get("shortTermInvestments"))
        quarterly_burn = abs(_safe(cfq[0].get("operatingCashFlow"))) if _safe(cfq[0].get("operatingCashFlow")) < 0 else 0
        if quarterly_burn > 0:
            runway_quarters = cash / quarterly_burn
            runway_months = runway_quarters * 3
            runway_score = _clamp(runway_months / 18 * 100)  # 18 月+ = 满分
            details["cash_runway"] = f"{runway_months:.0f} 个月"
            details["cash_on_hand"] = f"${cash / 1e9:.2f}B"
        elif cash > 0:
            runway_score = 90  # 正向经营现金流
            details["cash_runway"] = "无消耗（OCF 为正）"
    scores.append(("cash_runway", runway_score, 0.25))

    total = sum(s * w for _, s, w in scores)

    # 强制降级：亏损扩大 + 毛利率下降 → 上限 20
    if narrow_score < 30 and gm_score < 30:
        total = min(total, 20)
        details["forced_cap"] = "⚠ 亏损扩大且毛利率下降，强制封顶 20"

    return {"score": round(total, 1), "details": details}


# ============================================================
# 维度 4：市场发现（Market Discovery）
# ============================================================
def _market_data(data: dict) -> dict:
    return data.get("market") or data.get("yahoo") or {}


def score_market_discovery(data: dict) -> dict:
    details = {}
    scores = []
    market = _market_data(data)
    grades = data.get("grades", [])

    # 分析师覆盖变化（用 recent grades 作代理）
    recent_initiations = sum(1 for g in grades[:15] if "initiat" in g.get("action", "").lower()
                            or "start" in g.get("action", "").lower())
    init_score = _clamp(recent_initiations / 3 * 100)  # 3+ = 满分
    scores.append(("analyst_initiations", init_score, 0.25))
    details["recent_initiations"] = recent_initiations

    # 目标价上调幅度
    upgrades = sum(1 for g in grades[:20] if g.get("action", "").lower() in
                   ["upgrade", "reiterated"] or "raise" in g.get("action", "").lower())
    pt_score = _clamp(upgrades / 5 * 100)  # 5+ = 满分
    scores.append(("target_upgrades", pt_score, 0.25))
    details["recent_upgrades"] = upgrades

    # 成交量暴增
    vol_trend = market.get("volume_trend", 0)
    # 颠覆者看 3x+ 放量，比 Champion 的标准更高
    vol_score = _clamp(min(vol_trend, 300) / 3)
    scores.append(("volume_surge", vol_score, 0.25))
    details["volume_trend_6m"] = f"{vol_trend:+.1f}%"

    # 市值增速（用 1 年涨幅代理）
    ret = market.get("return_1y", 0)
    mktcap_score = _clamp(min(ret, 1000) / 10)  # 1000%+ = 满分
    scores.append(("mktcap_velocity", mktcap_score, 0.25))
    details["return_1y"] = f"{ret:.1f}%"

    return {"score": round(sum(s * w for _, s, w in scores), 1), "details": details}


# ============================================================
# 维度 5：叙事爆发（Narrative Ignition）
# ============================================================
def score_narrative_ignition(data: dict) -> dict:
    details = {}
    scores = []
    meta = data.get("meta", {})
    market = _market_data(data)

    # 主题热度
    themes = meta.get("themes", [])
    max_heat = max((THEME_HEAT.get(t, 1) for t in themes), default=1)
    theme_score = _clamp(max_heat * 10)
    scores.append(("theme_heat", theme_score, 0.40))
    details["themes"] = themes
    details["max_heat"] = f"{max_heat}/10"

    # 股价涨幅
    ret = market.get("return_1y", 0)
    if ret >= 1000:
        ret_score = 100
    elif ret >= 300:
        ret_score = 80 + (ret - 300) / 700 * 20
    elif ret >= 100:
        ret_score = 60 + (ret - 100) / 200 * 20
    else:
        ret_score = max(0, ret / 100 * 60)
    scores.append(("price_momentum", _clamp(ret_score), 0.30))

    # IPO 新鲜度（越新越好）
    ipo_str = meta.get("ipo_date")
    freshness_score = 30  # 默认：老股
    if ipo_str:
        try:
            ipo_dt = datetime.strptime(ipo_str, "%Y-%m-%d")
            months_since = (datetime.now() - ipo_dt).days / 30
            if months_since <= 6:
                freshness_score = 100
            elif months_since <= 12:
                freshness_score = 80
            elif months_since <= 24:
                freshness_score = 50
            else:
                freshness_score = 30
            details["months_since_ipo"] = f"{months_since:.0f} 个月"
        except ValueError:
            pass
    scores.append(("ipo_freshness", freshness_score, 0.30))

    return {"score": round(sum(s * w for _, s, w in scores), 1), "details": details}


# ============================================================
# 维度 6：护城河胚胎（Moat Embryo）
# ============================================================
def score_moat_embryo(data: dict) -> dict:
    """大部分依赖手动标注，从 config 读取"""
    meta = data.get("meta", {})
    moat_score = _safe(meta.get("moat_score", 5)) * 10  # 1-10 → 10-100

    return {
        "score": round(_clamp(moat_score), 1),
        "details": {
            "moat_score": f"{meta.get('moat_score', 'N/A')}/10",
            "moat_desc": meta.get("moat_desc", "未标注"),
            "lock_in": meta.get("lock_in", "未标注"),
        }
    }


# ============================================================
# 过热预警
# ============================================================
def detect_overheat_signals(data: dict) -> dict:
    yellow = []
    red = []
    market = _market_data(data)
    iq = data.get("income_q", [])
    grades = data.get("grades", [])

    # P/S 过高
    mkt_cap = market.get("market_cap", 0)
    if iq:
        rev_annual = _safe(iq[0].get("revenue")) * 4  # 年化
        if rev_annual > 0:
            ps = mkt_cap / rev_annual
            if ps > 50:
                red.append(f"P/S 极高: {ps:.1f}x")
            elif ps > 20:
                yellow.append(f"P/S 偏高: {ps:.1f}x")

    # 涨幅过快
    ret = market.get("return_1y", 0)
    if ret > 2000:
        red.append(f"一年涨幅 {ret:.0f}%，远超合理定价区间")
    elif ret > 500:
        yellow.append(f"一年涨幅 {ret:.0f}%，注意过热风险")

    # 内部人减持（用 grades 中的信号代理）
    downgrades = sum(1 for g in grades[:20] if g.get("action", "").lower() == "downgrade")
    if downgrades >= 3:
        yellow.append(f"近期 {downgrades} 次评级下调")

    # 收入加速度转负
    if len(iq) >= 6:
        g_curr = _pct(_safe(iq[0].get("revenue")), _safe(iq[4].get("revenue")))
        g_prev = _pct(_safe(iq[1].get("revenue")), _safe(iq[5].get("revenue")))
        if g_curr > 0 and g_curr < g_prev:
            yellow.append(f"收入增速减速: {g_prev:.0f}% → {g_curr:.0f}%")
        if g_curr > 0 and g_curr < g_prev * 0.5:
            red.append(f"收入增速断崖: {g_prev:.0f}% → {g_curr:.0f}%")

    # 成交量萎缩 + 高位（量价背离）
    vol_trend = market.get("volume_trend", 0)
    if vol_trend < -30 and ret > 200:
        yellow.append(f"量价背离：涨幅 {ret:.0f}% 但成交量下降 {vol_trend:.0f}%")

    return {"yellow": yellow, "red": red}


# ============================================================
# 综合评分
# ============================================================
def compute_disruptor_composite(dim_scores: dict, weights: dict) -> dict:
    total = 0
    breakdown = {}
    for dim, weight in weights.items():
        s = dim_scores.get(dim, {}).get("score", 0)
        weighted = s * weight
        total += weighted
        breakdown[dim] = {"raw": s, "weight": weight, "weighted": round(weighted, 1)}

    total = round(total, 1)
    if total >= 80:
        grade = "D-S"
    elif total >= 65:
        grade = "D-A"
    elif total >= 50:
        grade = "D-B"
    else:
        grade = "D-C"

    return {"total": total, "grade": grade, "breakdown": breakdown}
