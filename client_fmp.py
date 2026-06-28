"""
Era Disruptor Scanner — FMP API 客户端
基于官方 fmp-data SDK（替代 legacy v3 REST 端点）
"""

import os
import sys
import time
from datetime import date, timedelta
from threading import Lock
from typing import Any, Dict, List, Optional

try:
    from fmp_data import FMPDataClient
    HAS_FMP_DATA = True
except ImportError:
    HAS_FMP_DATA = False

from config import FMP_API_KEY, PROXY, FMP_RATE_LIMIT_PER_MINUTE


def setup_proxy(proxy: Optional[str] = None) -> Optional[Dict[str, str]]:
    """配置 Clash 等本地代理（默认 http://127.0.0.1:7890）。"""
    p = proxy if proxy is not None else PROXY
    if p:
        os.environ["HTTP_PROXY"] = p
        os.environ["HTTPS_PROXY"] = p
        return {"http": p, "https": p}
    return None


def get_proxies() -> Optional[Dict[str, str]]:
    """供 requests 使用的 proxies 字典。"""
    return setup_proxy()


def _calc_volume_trend(bars: List[Dict[str, Any]]) -> float:
    """近半年 vs 前半年成交量变化（%），与原先 Yahoo 逻辑一致。"""
    if len(bars) < 20:
        return 0.0
    sorted_bars = sorted(bars, key=lambda x: str(x.get("date") or ""))
    volumes = [float(b.get("volume") or 0) for b in sorted_bars]
    mid = len(volumes) // 2
    vol_recent = sum(volumes[mid:]) / len(volumes[mid:])
    vol_early = sum(volumes[:mid]) / len(volumes[:mid])
    return (vol_recent / vol_early - 1) * 100 if vol_early > 0 else 0.0


def _to_dict(obj: Any) -> Dict[str, Any]:
    if obj is None:
        return {}
    if hasattr(obj, "model_dump"):
        return obj.model_dump(by_alias=True)
    if hasattr(obj, "dict"):
        return obj.dict(by_alias=True)
    if isinstance(obj, dict):
        return obj
    return {}


def _to_dict_list(data: Any) -> List[Dict[str, Any]]:
    if not data:
        return []
    return [_to_dict(item) for item in data]


def _normalize_screener_item(item: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "symbol": item.get("symbol", ""),
        "companyName": item.get("companyName") or item.get("name", ""),
        "marketCap": item.get("marketCap") or item.get("mktCap") or item.get("market_cap", 0),
        "sector": item.get("sector", ""),
        "industry": item.get("industry", ""),
        "exchangeShortName": item.get("exchangeShortName") or item.get("exchange_short_name", ""),
    }


class RateLimiter:
    """FMP API 速率限制（Starter 300/min，默认留 20% 余量）。"""

    def __init__(self, max_calls_per_minute: int = 280):
        self.max_calls_per_minute = max_calls_per_minute
        self.min_interval = 60.0 / max_calls_per_minute
        self.last_call_time = 0.0
        self.lock = Lock()
        self.call_count = 0
        self.window_start = time.time()

    def wait_if_needed(self):
        with self.lock:
            current_time = time.time()
            if current_time - self.window_start >= 60:
                self.call_count = 0
                self.window_start = current_time
            if self.call_count >= self.max_calls_per_minute:
                sleep_time = 60 - (current_time - self.window_start)
                if sleep_time > 0:
                    time.sleep(sleep_time)
                    self.call_count = 0
                    self.window_start = time.time()
            elapsed = current_time - self.last_call_time
            if elapsed < self.min_interval:
                time.sleep(self.min_interval - elapsed)
            self.last_call_time = time.time()
            self.call_count += 1


class FMPClient:
    """基于 fmp-data SDK 的 FMP 客户端，输出字段兼容 legacy v3 camelCase。"""

    _rate_limiter = RateLimiter(FMP_RATE_LIMIT_PER_MINUTE)

    def __init__(self, api_key: Optional[str] = None, proxy: Optional[str] = None,
                 rate_limit: Optional[int] = None):
        if not HAS_FMP_DATA:
            raise ImportError("fmp-data 未安装，请运行: pip install fmp-data>=2.2.0")
        if rate_limit:
            self._rate_limiter = RateLimiter(rate_limit)
        setup_proxy(proxy)
        self.api_key = api_key or FMP_API_KEY
        self.client = FMPDataClient(api_key=self.api_key, timeout=30)
        self.call_count = 0

    def _request(self, label: str, fn):
        self._rate_limiter.wait_if_needed()
        try:
            result = fn()
            self.call_count += 1
            return result
        except Exception as e:
            print(f"  [FMP] {label}: {e}", file=sys.stderr)
            return None

    def income_q(self, ticker: str, n: int = 8) -> List[Dict[str, Any]]:
        data = self._request(
            f"income-statement/{ticker}",
            lambda: self.client.fundamental.get_income_statement(
                ticker, period="quarter", limit=n),
        )
        return _to_dict_list(data)

    def cashflow_q(self, ticker: str, n: int = 8) -> List[Dict[str, Any]]:
        data = self._request(
            f"cash-flow/{ticker}",
            lambda: self.client.fundamental.get_cash_flow(
                ticker, period="quarter", limit=n),
        )
        return _to_dict_list(data)

    def balance_q(self, ticker: str, n: int = 8) -> List[Dict[str, Any]]:
        data = self._request(
            f"balance-sheet/{ticker}",
            lambda: self.client.fundamental.get_balance_sheet(
                ticker, period="quarter", limit=n),
        )
        return _to_dict_list(data)

    def surprises(self, ticker: str) -> List[Dict[str, Any]]:
        data = self._request(
            f"earnings-surprises/{ticker}",
            lambda: self.client.intelligence.get_earnings_surprises(ticker),
        )
        return _to_dict_list(data)

    def grades(self, ticker: str, n: int = 30) -> List[Dict[str, Any]]:
        data = self._request(
            f"grades/{ticker}",
            lambda: self.client.intelligence.get_grades(ticker, page=0),
        )
        items = _to_dict_list(data)
        return items[:n] if items else []

    def stock_screener(self, **params) -> List[Dict[str, Any]]:
        """Stock screener；支持 legacy camelCase 与 SDK snake_case 参数名。"""
        alias_map = {
            "marketCapMoreThan": "market_cap_more_than",
            "marketCapLowerThan": "market_cap_less_than",
            "volumeMoreThan": "volume_more_than",
            "volumeLessThan": "volume_less_than",
            "priceMoreThan": "price_more_than",
            "priceLessThan": "price_less_than",
            "exchange": "exchange",
            "sector": "sector",
            "industry": "industry",
            "limit": "limit",
            "country": "country",
        }
        sdk_params = {}
        for key, value in params.items():
            if value is None:
                continue
            sdk_key = alias_map.get(key, key)
            sdk_params[sdk_key] = value

        data = self._request(
            "stock-screener",
            lambda: self.client.market.get_company_screener(**sdk_params),
        )
        return [_normalize_screener_item(_to_dict(item)) for item in (data or [])]

    def profile(self, ticker: str) -> Dict[str, Any]:
        data = self._request(
            f"profile/{ticker}",
            lambda: self.client.company.get_profile(ticker),
        )
        return _to_dict(data)

    def quote(self, ticker: str) -> Dict[str, Any]:
        data = self._request(
            f"quote/{ticker}",
            lambda: self.client.company.get_quote(symbol=ticker),
        )
        return _to_dict(data)

    def price_change(self, ticker: str) -> Dict[str, Any]:
        data = self._request(
            f"price-change/{ticker}",
            lambda: self.client.company.get_stock_price_change(symbol=ticker),
        )
        return _to_dict(data)

    def historical_daily(self, ticker: str, days: int = 365) -> List[Dict[str, Any]]:
        to_d = date.today()
        from_d = to_d - timedelta(days=days)
        data = self._request(
            f"historical/{ticker}",
            lambda: self.client.company.get_historical_prices(
                symbol=ticker, from_date=from_d, to_date=to_d),
        )
        if data is None:
            return []
        bars = data.historical if hasattr(data, "historical") else []
        return _to_dict_list(bars)

    def market_data(self, ticker: str) -> Dict[str, Any]:
        """
        行情数据（替代 Yahoo Finance）：市值、现价、1 年涨幅、成交量趋势。
        字段与 scoring 模块兼容。
        """
        result = {
            "market_cap": 0,
            "current_price": 0,
            "sector": "",
            "industry": "",
            "return_1y": 0,
            "volume_trend": 0,
        }

        quote = self.quote(ticker)
        if quote:
            result["market_cap"] = float(
                quote.get("marketCap") or quote.get("market_cap") or 0)
            result["current_price"] = float(quote.get("price") or 0)

        pch = self.price_change(ticker)
        if pch:
            result["return_1y"] = float(
                pch.get("1Y") or pch.get("one_year") or 0)

        bars = self.historical_daily(ticker)
        if bars:
            result["volume_trend"] = _calc_volume_trend(bars)
            if not result["return_1y"] and len(bars) >= 20:
                sorted_bars = sorted(bars, key=lambda x: str(x.get("date") or ""))
                first_close = float(sorted_bars[0].get("close") or 0)
                last_close = float(sorted_bars[-1].get("close") or 0)
                if first_close > 0:
                    result["return_1y"] = (last_close / first_close - 1) * 100

        if not result["sector"] or not result["market_cap"]:
            profile = self.profile(ticker)
            if profile:
                result["sector"] = profile.get("sector") or result["sector"]
                result["industry"] = profile.get("industry") or result["industry"]
                if not result["market_cap"]:
                    result["market_cap"] = float(
                        profile.get("mktCap") or profile.get("market_cap") or 0)

        return result
