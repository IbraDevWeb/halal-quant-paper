"""Free, no-API-key public EOD market data & ECB EUR/USD FX fetchers (stdlib only).

Used strictly for Phase 7/9 forward paper-trading (virtual EUR portfolios on real
daily closing prices). Never sends orders, never uses unfinished intraday bars.
"""
from __future__ import annotations

import csv
import io
import json
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Callable

from .data import DataError, day, dec, now

USER_AGENT = "HALAL-QUANT-AI-PaperBot/0.9 (+personal-research-paper-only)"
MAX_HTTP_BYTES = 8 * 1024 * 1024


def default_http_get(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json,text/csv,application/xml,*/*",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(MAX_HTTP_BYTES + 1)
            if len(body) > MAX_HTTP_BYTES:
                raise DataError("réponse HTTP trop volumineuse")
            return body
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise DataError(f"échec récupération réseau ({url[:60]}...): {exc}") from exc


def parse_yahoo_chart(body: bytes, symbol: str, *, as_of_day: str) -> dict[str, Any]:
    """Parse Yahoo Finance v8 chart JSON into strictly completed daily EOD bars (< as_of_day)."""
    try:
        raw = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise DataError(f"JSON Yahoo invalide pour {symbol}") from exc

    chart = raw.get("chart") if isinstance(raw, dict) else None
    if not isinstance(chart, dict) or chart.get("error"):
        raise DataError(f"erreur Yahoo pour {symbol}: {chart.get('error') if isinstance(chart, dict) else 'inconnue'}")
    results = chart.get("result")
    if not isinstance(results, list) or not results:
        raise DataError(f"aucune donnée Yahoo pour {symbol}")

    item = results[0]
    meta = item.get("meta", {})
    currency = meta.get("currency", "USD")
    timestamps = item.get("timestamp") or []
    ind = item.get("indicators", {})
    quote_list = ind.get("quote") or [{}]
    adj_list = ind.get("adjclose") or [{}]
    closes = quote_list[0].get("close") or []
    volumes = quote_list[0].get("volume") or []
    adjcloses = adj_list[0].get("adjclose") or closes

    if not timestamps or len(timestamps) != len(closes):
        raise DataError(f"série Yahoo incohérente pour {symbol}")

    # Deduplicate by UTC session day, keeping strictly completed sessions (< as_of_day)
    by_day: dict[str, dict[str, Any]] = {}
    for idx, ts in enumerate(timestamps):
        if ts is None:
            continue
        cl = closes[idx] if idx < len(closes) else None
        adj = adjcloses[idx] if idx < len(adjcloses) else cl
        vol = volumes[idx] if idx < len(volumes) else 0
        if cl is None or adj is None:
            continue
        try:
            cl_f = float(cl)
            adj_f = float(adj)
            vol_i = int(vol) if vol is not None else 0
        except (TypeError, ValueError):
            continue
        if cl_f <= 0 or adj_f <= 0 or vol_i < 0:
            continue
        sess = datetime.fromtimestamp(int(ts), tz=timezone.utc).date().isoformat()
        if sess >= as_of_day:
            continue  # Anti-lookahead: never use unfinished same-day or future candle
        by_day[sess] = {
            "session": sess,
            "close": format(cl_f, ".6f"),
            "adj_close": format(adj_f, ".6f"),
            "volume": vol_i,
        }

    bars = [by_day[d] for d in sorted(by_day)]
    if not bars:
        raise DataError(f"aucune clôture journalière terminée avant {as_of_day} pour {symbol}")

    # Normalize UK pence (GBp / GBX) to GBP if encountered on LSE ETFs
    if currency in ("GBp", "GBX"):
        currency = "GBP"
        for b in bars:
            b["close"] = format(float(b["close"]) / 100.0, ".6f")
            b["adj_close"] = format(float(b["adj_close"]) / 100.0, ".6f")

    return {
        "symbol": symbol,
        "provider": "YAHOO_FINANCE_EOD",
        "currency": currency,
        "bars": bars,
        "latest_session": bars[-1]["session"],
        "latest_close": bars[-1]["close"],
    }


def parse_stooq_csv(body: bytes, symbol: str, *, as_of_day: str, currency: str = "USD") -> dict[str, Any]:
    """Parse Stooq daily CSV (Date,Open,High,Low,Close,Volume) strictly < as_of_day."""
    text = body.decode("utf-8", errors="replace").strip()
    if not text or "No data" in text:
        raise DataError(f"aucune donnée Stooq pour {symbol}")
    reader = csv.DictReader(io.StringIO(text))
    by_day: dict[str, dict[str, Any]] = {}
    for row in reader:
        d_raw = (row.get("Date") or "").strip()
        c_raw = (row.get("Close") or "").strip()
        v_raw = (row.get("Volume") or "0").strip()
        if not d_raw or not c_raw:
            continue
        try:
            sess = day(d_raw)
            cl_f = float(c_raw)
            vol_i = int(float(v_raw)) if v_raw else 0
        except (DataError, ValueError):
            continue
        if cl_f <= 0 or vol_i < 0 or sess >= as_of_day:
            continue
        by_day[sess] = {
            "session": sess,
            "close": format(cl_f, ".6f"),
            "adj_close": format(cl_f, ".6f"),
            "volume": vol_i,
        }
    bars = [by_day[d] for d in sorted(by_day)]
    if not bars:
        raise DataError(f"aucune clôture Stooq valide avant {as_of_day} pour {symbol}")
    return {
        "symbol": symbol,
        "provider": "STOOQ_EOD",
        "currency": currency,
        "bars": bars,
        "latest_session": bars[-1]["session"],
        "latest_close": bars[-1]["close"],
    }


def fetch_instrument_eod(
    *,
    yahoo_symbol: str,
    stooq_symbol: str | None = None,
    expected_currency: str = "USD",
    as_of_day: str,
    http_get: Callable[[str], bytes] = default_http_get,
    sleep_sec: float = 0.25,
) -> dict[str, Any]:
    """Fetch real EOD daily history with automatic Yahoo -> Stooq fallback."""
    errors: list[str] = []
    y_url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_symbol}?range=2y&interval=1d&events=div%2Csplits"
    try:
        body = http_get(y_url)
        res = parse_yahoo_chart(body, yahoo_symbol, as_of_day=as_of_day)
        res["source_url"] = y_url
        res["fetched_at"] = now()
        if sleep_sec > 0:
            time.sleep(sleep_sec)
        return res
    except DataError as exc:
        errors.append(f"Yahoo: {exc}")

    if stooq_symbol:
        s_url = f"https://stooq.com/q/d/l/?s={stooq_symbol}&i=d"
        try:
            body = http_get(s_url)
            res = parse_stooq_csv(body, stooq_symbol, as_of_day=as_of_day, currency=expected_currency)
            res["source_url"] = s_url
            res["fetched_at"] = now()
            if sleep_sec > 0:
                time.sleep(sleep_sec)
            return res
        except DataError as exc:
            errors.append(f"Stooq: {exc}")

    raise DataError(f"impossible de récupérer les cours réels de {yahoo_symbol} ({' ; '.join(errors)})")


def parse_frankfurter_fx(body: bytes, *, as_of_day: str) -> dict[str, Any]:
    try:
        raw = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise DataError("JSON Frankfurter FX invalide") from exc
    rates = raw.get("rates") if isinstance(raw, dict) else None
    if not isinstance(rates, dict):
        raise DataError("taux Frankfurter absents")
    # Support both single-date and time-series response
    if "USD" in rates and isinstance(rates["USD"], (int, float)):
        d_str = day(raw.get("date"))
        if d_str >= as_of_day:
            raise DataError("taux FX du jour en cours refusé")
        usd_val = Decimal(str(rates["USD"]))
        if usd_val <= 0:
            raise DataError("taux EUR/USD invalide")
        return {"pair": "EUR/USD", "session": d_str, "rate": format(usd_val, ".6f"), "provider": "ECB_FRANKFURTER"}
    valid = []
    for d_k, obj in rates.items():
        try:
            d_iso = day(d_k)
        except DataError:
            continue
        if d_iso < as_of_day and isinstance(obj, dict) and "USD" in obj:
            val = Decimal(str(obj["USD"]))
            if val > 0:
                valid.append((d_iso, val))
    if not valid:
        raise DataError("aucun taux EUR/USD antérieur trouvé")
    valid.sort(key=lambda x: x[0])
    d_last, r_last = valid[-1]
    return {"pair": "EUR/USD", "session": d_last, "rate": format(r_last, ".6f"), "provider": "ECB_FRANKFURTER"}


def parse_ecb_xml_fx(body: bytes, *, as_of_day: str) -> dict[str, Any]:
    """Parse official ECB eurofxref-hist-90d.xml directly."""
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        raise DataError("XML BCE FX invalide") from exc
    valid = []
    for cube in root.iter():
        if cube.tag.endswith("Cube") and "time" in cube.attrib:
            d_str = cube.attrib["time"]
            try:
                d_iso = day(d_str)
            except DataError:
                continue
            if d_iso >= as_of_day:
                continue
            for child in cube:
                if child.attrib.get("currency") == "USD" and "rate" in child.attrib:
                    val = dec(child.attrib["rate"])
                    if val > 0:
                        valid.append((d_iso, val))
    if not valid:
        raise DataError("aucun taux EUR/USD BCE valide trouvé")
    valid.sort(key=lambda x: x[0])
    d_last, r_last = valid[-1]
    return {"pair": "EUR/USD", "session": d_last, "rate": format(r_last, ".6f"), "provider": "ECB_OFFICIAL_XML"}


def fetch_eur_usd_fx(
    *,
    as_of_day: str,
    http_get: Callable[[str], bytes] = default_http_get,
) -> dict[str, Any]:
    """Fetch official ECB EUR/USD daily closing rate strictly < as_of_day."""
    start_d = (date.fromisoformat(as_of_day) - timedelta(days=15)).isoformat()
    end_d = (date.fromisoformat(as_of_day) - timedelta(days=1)).isoformat()
    f_url = f"https://api.frankfurter.app/{start_d}..{end_d}?from=EUR&to=USD"
    errors: list[str] = []
    try:
        res = parse_frankfurter_fx(http_get(f_url), as_of_day=as_of_day)
        res["source_url"] = f_url
        res["fetched_at"] = now()
        return res
    except DataError as exc:
        errors.append(f"Frankfurter: {exc}")

    ecb_url = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist-90d.xml"
    try:
        res = parse_ecb_xml_fx(http_get(ecb_url), as_of_day=as_of_day)
        res["source_url"] = ecb_url
        res["fetched_at"] = now()
        return res
    except DataError as exc:
        errors.append(f"ECB XML: {exc}")

    raise DataError(f"impossible de récupérer le taux EUR/USD réel ({' ; '.join(errors)})")
