"""Annual financials for each constituent, from SEC EDGAR company facts (XBRL).

For each company: find its latest 10-K fiscal year, then read revenue, operating
income, net income, diluted EPS, total assets, stockholders' equity and
operating cash flow reported for that fiscal year, plus the latest shares
outstanding from the cover page. Values not reported under the tags below stay
blank.

SEC asks automated clients to declare a contact in the User-Agent and to stay
under 10 requests a second: https://www.sec.gov/os/accessing-edgar-data
"""

import csv
import gzip
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date

USER_AGENT = os.environ.get("SEC_USER_AGENT", "DataHub core datasets datahub@datopian.com")
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
EDGAR_URL = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik:010d}&type=10-K"
PAUSE = 0.15  # about 6 requests a second
ANNUAL_FORMS = {"10-K", "10-K/A"}

# Tags tried in order; the first one reported for the fiscal year wins.
REVENUE_TAGS = [
    "Revenues",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "SalesRevenueNet",
    "RevenuesNetOfInterestExpense",
]
FLOW_TAGS = {
    "Operating Income": ["OperatingIncomeLoss"],
    "Net Income": ["NetIncomeLoss"],
    "EPS Diluted": ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"],
    "Operating Cash Flow": [
        "NetCashProvidedByUsedInOperatingActivities",
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
    ],
}
INSTANT_TAGS = {
    "Total Assets": ["Assets"],
    "Stockholders Equity": [
        "StockholdersEquity",
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
    ],
}

FIELDS = [
    "Symbol",
    "Name",
    "Sector",
    "CIK",
    "Fiscal Year End",
    "Revenue",
    "Revenue Tag",
    "Operating Income",
    "Net Income",
    "EPS Diluted",
    "Total Assets",
    "Stockholders Equity",
    "Operating Cash Flow",
    "Shares Outstanding",
    "Shares Outstanding Date",
    "10-K Filed",
    "SEC Filings",
]


def get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                return json.loads(body)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if attempt == 3:
                raise
        except (urllib.error.URLError, http.client.IncompleteRead, TimeoutError):
            if attempt == 3:
                raise
        time.sleep(2 * (attempt + 1))


def is_annual(fact) -> bool:
    if fact.get("form") not in ANNUAL_FORMS or "start" not in fact:
        return False
    days = (date.fromisoformat(fact["end"]) - date.fromisoformat(fact["start"])).days
    return 340 <= days <= 380


def annual_facts(gaap, tag):
    for unit_facts in gaap.get(tag, {}).get("units", {}).values():
        yield from (f for f in unit_facts if is_annual(f))


def value_at(gaap, tags, end, flow: bool):
    """Value for the period ending `end`, from the latest 10-K that reports it."""
    for tag in tags:
        candidates = []
        for unit_facts in gaap.get(tag, {}).get("units", {}).values():
            for f in unit_facts:
                if f.get("end") != end or f.get("form") not in ANNUAL_FORMS:
                    continue
                if flow and not is_annual(f):
                    continue
                if not flow and "start" in f:
                    continue
                candidates.append(f)
        if candidates:
            best = max(candidates, key=lambda f: f["filed"])
            return best["val"], tag, best["filed"]
    return None, None, None


def shares_outstanding(facts):
    entries = facts.get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", [])
    if not entries:
        return None, None
    latest = max(entries, key=lambda f: (f["filed"], f["end"]))
    # Companies with several share classes report one entry per class in the same filing.
    same = [f["val"] for f in entries if f["accn"] == latest["accn"] and f["end"] == latest["end"]]
    return sum(same), latest["end"]


def company_row(symbol, name, sector, cik):
    row = dict.fromkeys(FIELDS, "")
    row.update({"Symbol": symbol, "Name": name, "Sector": sector})
    if cik is None:
        return row
    row["CIK"] = f"{cik:010d}"
    row["SEC Filings"] = EDGAR_URL.format(cik=cik)

    facts = get_json(FACTS_URL.format(cik=cik))
    time.sleep(PAUSE)
    if not facts:
        return row
    gaap = facts.get("facts", {}).get("us-gaap", {})

    # The fiscal year: the latest annual period reported in a 10-K.
    ends = [f["end"] for tag in ["NetIncomeLoss", *REVENUE_TAGS, "Assets"] for f in annual_facts(gaap, tag)]
    if not ends:
        ends = [
            f["end"]
            for units in gaap.get("Assets", {}).get("units", {}).values()
            for f in units
            if f.get("form") in ANNUAL_FORMS
        ]
    if ends:
        fy_end = max(ends)
        row["Fiscal Year End"] = fy_end
        filed = []
        val, tag, f = value_at(gaap, REVENUE_TAGS, fy_end, flow=True)
        row["Revenue"], row["Revenue Tag"] = ("", "") if val is None else (val, tag)
        filed.append(f)
        for field, tags in FLOW_TAGS.items():
            val, _, f = value_at(gaap, tags, fy_end, flow=True)
            row[field] = "" if val is None else val
            filed.append(f)
        for field, tags in INSTANT_TAGS.items():
            val, _, f = value_at(gaap, tags, fy_end, flow=False)
            row[field] = "" if val is None else val
            filed.append(f)
        filed = [f for f in filed if f]
        row["10-K Filed"] = min(filed) if filed else ""

    shares, shares_date = shares_outstanding(facts)
    if shares is not None:
        row["Shares Outstanding"], row["Shares Outstanding Date"] = shares, shares_date
    return row


def main():
    with open("../data/constituents.csv", newline="") as f:
        constituents = list(csv.DictReader(f))

    tickers = get_json(TICKERS_URL)
    time.sleep(PAUSE)
    cik_by_ticker = {t["ticker"].upper(): int(t["cik_str"]) for t in tickers.values()}

    rows, missing = [], []
    for i, c in enumerate(constituents, 1):
        symbol = c["Symbol"].strip()
        cik = cik_by_ticker.get(symbol.upper().replace(".", "-"))
        if cik is None:
            missing.append(symbol)
        rows.append(company_row(symbol, c["Name"], c["Sector"], cik))
        if i % 50 == 0:
            print(f"{i}/{len(constituents)}")

    with open("../data/constituents-financials.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    filled = sum(1 for r in rows if r["Fiscal Year End"])
    with_rev = sum(1 for r in rows if r["Revenue"] != "")
    print(f"{len(rows)} companies; {filled} with a 10-K fiscal year; {with_rev} with revenue")
    if missing:
        print(f"No CIK for: {', '.join(missing)}")
    if filled < 0.9 * len(rows):
        sys.exit("Fewer than 90% of companies have 10-K data; check the SEC API")


if __name__ == "__main__":
    main()
