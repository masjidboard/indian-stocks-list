import csv
import gzip
import io
import json
from datetime import datetime, timezone
import requests

UPSTOX_NSE_URL = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
UPSTOX_BSE_URL = "https://assets.upstox.com/market-quote/instruments/exchange/BSE.json.gz"
NSE_CSV_BACKUP_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept-Encoding": "gzip, deflate",
}

VALID_NSE_TYPES = {"EQ", "BE", "SM", "ST", "BZ", "BL", "E1"}
EXCLUDED_BSE_TYPES = {"F", "G", "D", "W"}


def download_gzip_json(url):
    resp = requests.get(url, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    raw = gzip.decompress(resp.content)
    return json.loads(raw.decode("utf-8"))


def fetch_nse_stocks():
    nse_map = {}
    nse_isins = set()

    try:
        data = download_gzip_json(UPSTOX_NSE_URL)
        for item in data:
            if item.get("segment") != "NSE_EQ":
                continue
            inst_type = str(item.get("instrument_type") or "").strip().upper()
            if inst_type not in VALID_NSE_TYPES:
                continue

            symbol = str(item.get("trading_symbol") or "").strip()
            name = str(item.get("name") or item.get("short_name") or "").strip()
            isin = str(item.get("isin") or "").strip()

            if symbol and name:
                nse_map[symbol] = {
                    "name": name,
                    "symbol": symbol,
                    "ticker": f"NSE:{symbol}",
                    "exchange": "NSE",
                    "isin": isin,
                }
                if isin:
                    nse_isins.add(isin)

        print(f"Upstox NSE fetched: {len(nse_map)} stocks")
        if len(nse_map) >= 1500:
            return nse_map, nse_isins
    except Exception as e:
        print(f"Upstox NSE failed, trying NSE CSV backup: {e}")

    resp = requests.get(NSE_CSV_BACKUP_URL, headers=HEADERS, timeout=45)
    resp.raise_for_status()
    text = resp.content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        clean = {k.strip().upper(): (v.strip() if v else "") for k, v in row.items() if k}
        symbol = clean.get("SYMBOL", "")
        name = clean.get("NAME OF COMPANY", "")
        isin = clean.get("ISIN NUMBER", "")
        if symbol and name:
            nse_map[symbol] = {
                "name": name,
                "symbol": symbol,
                "ticker": f"NSE:{symbol}",
                "exchange": "NSE",
                "isin": isin,
            }
            if isin:
                nse_isins.add(isin)

    print(f"Backup NSE CSV fetched: {len(nse_map)} stocks")
    return nse_map, nse_isins


def fetch_bse_only_stocks(nse_isins):
    bse_stocks = []
    seen_codes = set()

    data = download_gzip_json(UPSTOX_BSE_URL)
    for item in data:
        if item.get("segment") != "BSE_EQ":
            continue

        inst_type = str(item.get("instrument_type") or "").strip().upper()
        if inst_type in EXCLUDED_BSE_TYPES:
            continue

        isin = str(item.get("isin") or "").strip()
        if not isin.startswith(("INE", "INF")):
            continue

        if isin in nse_isins:
            continue

        code = str(item.get("exchange_token") or "").strip()
        symbol = str(item.get("trading_symbol") or code).strip()
        name = str(item.get("name") or item.get("short_name") or "").strip()

        if code.isdigit() and name and code not in seen_codes:
            seen_codes.add(code)
            bse_stocks.append({
                "name": name,
                "symbol": symbol,
                "ticker": f"BOM:{code}",
                "exchange": "BSE",
            })

    print(f"Upstox BSE-only fetched: {len(bse_stocks)} stocks")
    return bse_stocks


def main():
    nse_map, nse_isins = fetch_nse_stocks()
    if len(nse_map) < 1000:
        raise SystemExit(f"Safety stop: NSE stock count too low ({len(nse_map)})")

    bse_stocks = fetch_bse_only_stocks(nse_isins)
    if len(bse_stocks) < 500:
        raise SystemExit(f"Safety stop: BSE stock count too low ({len(bse_stocks)})")

    combined = []
    for s in nse_map.values():
        combined.append({
            "name": s["name"],
            "symbol": s["symbol"],
            "ticker": s["ticker"],
            "exchange": s["exchange"],
        })
    combined.extend(bse_stocks)
    combined.sort(key=lambda x: x["name"].lower())

    output = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "nse_count": len(nse_map),
        "bse_count": len(bse_stocks),
        "count": len(combined),
        "stocks": combined,
    }

    with open("stocks.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, separators=(",", ":"))

    print(f"Done! Total stocks saved: {len(combined)}")


if __name__ == "__main__":
    main()
  
