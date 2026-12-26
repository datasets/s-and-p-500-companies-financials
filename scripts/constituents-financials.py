"""Annual financials for each constituent, from SEC EDGAR company facts (XBRL).

For each company: find its latest 10-K fiscal year, then read revenue, operating
income, net income, diluted EPS, total assets, stockholders' equity, operating
cash flow and diluted weighted-average shares reported for that fiscal year.
Values not reported under the tags below stay blank; nothing is estimated.

SEC asks automated clients to declare a contact in the User-Agent and to stay
under 10 requests a second: https://www.sec.gov/os/accessing-edgar-data

Set SEC_CACHE_DIR to a folder to keep the downloaded company facts (gzipped)
between runs while working on this script.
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
CACHE_DIR = os.environ.get("SEC_CACHE_DIR")
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
EDGAR_URL = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik:010d}&type=10-K"
PAUSE = 0.15  # about 6 requests a second
ANNUAL_FORMS = {"10-K", "10-K/A"}

# Tickers whose 10-K filings sit under an earlier registrant than the CIK in
# SEC's ticker list (e.g. a new holding company that has not filed a 10-K yet).
# Used only when the listed CIK has no 10-K data.
PREDECESSOR_CIK = {
    "XOM": 34088,  # Exxon Mobil Corp; ticker now maps to ExxonMobil Holdings Corp
    "SYY": 96021,  # Sysco Corp; ticker now maps to a new registrant without a 10-K
}

# Companies whose `Revenues` tag is not their total revenue: their contract
# revenue equals the total in their income statement (checked against the
# filings, revenue = gross profit + cost of revenue).
REVENUE_TAG_OVERRIDE = {
    "NTAP": "RevenueFromContractWithCustomerExcludingAssessedTax",  # NetApp
    "ARES": "RevenueFromContractWithCustomerExcludingAssessedTax",  # Ares Management
}

# Checked: `Revenues` is the total even though contract revenue is larger
# (revenue = operating income + costs and expenses in the filing).
REVENUES_CHECKED = {"WMB"}

USD = ("USD",)
USD_PER_SHARE = ("USD/shares",)
SHARES = ("shares",)

# Total revenue. `Revenues` is the reported total wherever a company tags it.
# Otherwise the first tag below that the company reports wins; the last group
# is a fallback where the largest reported figure is taken (for example a
# property company that reports lease income and a small "contract" revenue).
REVENUE_TOTAL_TAGS = [
    "Revenues",
    "RevenuesNetOfInterestExpense",  # brokers, card issuers: total net revenue
    "RegulatedAndUnregulatedOperatingRevenue",  # utilities
]
# Banks: total revenue = net interest income + noninterest income, both as reported.
BANK_REVENUE_TAGS = ("InterestIncomeExpenseNet", "NoninterestIncome")
REVENUE_FALLBACK_TAGS = [
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "SalesRevenueNet",
    "OperatingLeaseLeaseIncome",
]
# Revenue including excise and similar taxes: a candidate only when the company
# does not also report the figure excluding them.
REVENUE_TAX_INCLUSIVE_TAGS = ["RevenueFromContractWithCustomerIncludingAssessedTax"]

# Net income attributable to the company. Some companies only tag consolidated
# profit (ProfitLoss), so subtract the non-controlling interests' share.
NET_INCOME_TAG = "NetIncomeLoss"
PROFIT_TAG = "ProfitLoss"
NCI_TAG = "NetIncomeLossAttributableToNoncontrollingInterest"
NET_INCOME_COMMON_TAG = "NetIncomeLossAvailableToCommonStockholdersBasic"

FLOW_TAGS = {
    "Operating Income": (["OperatingIncomeLoss"], USD),
    "EPS Diluted": (["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"], USD_PER_SHARE),
    "Operating Cash Flow": (
        [
            "NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        ],
        USD,
    ),
    "Diluted Shares": (["WeightedAverageNumberOfDilutedSharesOutstanding"], SHARES),
}
EQUITY_TAGS = [
    "StockholdersEquity",
    "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
]
# A diluted share count below this is a scaling error in the filing (e.g. a
# count reported in millions); it is left blank rather than corrected.
MIN_SHARES = 1_000_000
STALE_DAYS = 470  # about 15 months: a fiscal year plus the 90-day filing window, plus slack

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
    "Net Income Tag",
    "EPS Diluted",
    "Total Assets",
    "Stockholders Equity",
    "Equity Tag",
    "Operating Cash Flow",
    "Diluted Shares",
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
        except (urllib.error.URLError, http.client.IncompleteRead, TimeoutError, ConnectionError):
            if attempt == 3:
                raise
        time.sleep(2 * (attempt + 1))


def get_facts(cik: int):
    path = os.path.join(CACHE_DIR, f"CIK{cik:010d}.json.gz") if CACHE_DIR else None
    if path and os.path.exists(path):
        with gzip.open(path) as f:
            return json.load(f)
    facts = get_json(FACTS_URL.format(cik=cik))
    time.sleep(PAUSE)
    if path and facts is not None:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with gzip.open(path, "wt") as f:
            json.dump(facts, f)
    return facts


def is_annual(fact) -> bool:
    if fact.get("form") not in ANNUAL_FORMS or "start" not in fact:
        return False
    days = (date.fromisoformat(fact["end"]) - date.fromisoformat(fact["start"])).days
    return 340 <= days <= 380


def units_of(gaap, tag, units):
    reported = gaap.get(tag, {}).get("units", {})
    for unit in units:
        yield from reported.get(unit, [])


def fact_at(gaap, tag, end, units, flow: bool):
    """The fact for the period ending `end`, from the latest 10-K that reports it."""
    candidates = []
    for f in units_of(gaap, tag, units):
        if f.get("end") != end or f.get("form") not in ANNUAL_FORMS:
            continue
        if flow and not is_annual(f):
            continue
        if not flow and "start" in f:
            continue
        candidates.append(f)
    return max(candidates, key=lambda f: f["filed"]) if candidates else None


def first_at(gaap, tags, end, units, flow: bool):
    for tag in tags:
        f = fact_at(gaap, tag, end, units, flow)
        if f:
            return f["val"], tag, f["filed"]
    return None, None, None


def revenue_at(gaap, end, symbol=None):
    """(value, tag description, filed dates) for total revenue, or Nones."""
    if symbol in REVENUE_TAG_OVERRIDE:
        val, tag, filed = first_at(gaap, [REVENUE_TAG_OVERRIDE[symbol]], end, USD, flow=True)
        if val is not None:
            return val, tag, [filed]
    val, tag, filed = first_at(gaap, REVENUE_TOTAL_TAGS, end, USD, flow=True)
    if val is not None:
        return val, tag, [filed]
    nii, other = (fact_at(gaap, t, end, USD, flow=True) for t in BANK_REVENUE_TAGS)
    if nii and other:
        return nii["val"] + other["val"], " + ".join(BANK_REVENUE_TAGS), [nii["filed"], other["filed"]]
    found = [(f["val"], t, f["filed"]) for t in REVENUE_FALLBACK_TAGS if (f := fact_at(gaap, t, end, USD, flow=True))]
    if not any(t == REVENUE_FALLBACK_TAGS[0] for _, t, _ in found):
        found += [(f["val"], t, f["filed"]) for t in REVENUE_TAX_INCLUSIVE_TAGS if (f := fact_at(gaap, t, end, USD, flow=True))]
    if found:
        val, tag, filed = max(found)
        return val, tag, [filed]
    return None, None, []


def net_income_at(gaap, end):
    f = fact_at(gaap, NET_INCOME_TAG, end, USD, flow=True)
    if f:
        return f["val"], NET_INCOME_TAG, [f["filed"]]
    profit = fact_at(gaap, PROFIT_TAG, end, USD, flow=True)
    if profit:
        nci = fact_at(gaap, NCI_TAG, end, USD, flow=True)
        if nci:
            return profit["val"] - nci["val"], f"{PROFIT_TAG} - {NCI_TAG}", [profit["filed"], nci["filed"]]
        return profit["val"], PROFIT_TAG, [profit["filed"]]
    f = fact_at(gaap, NET_INCOME_COMMON_TAG, end, USD, flow=True)
    if f:
        return f["val"], NET_INCOME_COMMON_TAG, [f["filed"]]
    return None, None, []


def fiscal_year_end(gaap):
    """The latest annual period reported in a 10-K, or None."""
    tags = [NET_INCOME_TAG, PROFIT_TAG, *REVENUE_TOTAL_TAGS, *REVENUE_FALLBACK_TAGS, *REVENUE_TAX_INCLUSIVE_TAGS]
    ends = [f["end"] for tag in tags for f in units_of(gaap, tag, USD) if is_annual(f)]
    if not ends:
        ends = [f["end"] for f in units_of(gaap, "Assets", USD) if f.get("form") in ANNUAL_FORMS]
    return max(ends) if ends else None


def company_row(symbol, name, sector, cik, warnings):
    row = dict.fromkeys(FIELDS, "")
    row.update({"Symbol": symbol, "Name": name, "Sector": sector})
    if cik is None:
        return row

    facts = get_facts(cik)
    gaap = (facts or {}).get("facts", {}).get("us-gaap", {})
    fy_end = fiscal_year_end(gaap)
    if fy_end is None and symbol in PREDECESSOR_CIK:
        cik = PREDECESSOR_CIK[symbol]
        facts = get_facts(cik)
        gaap = (facts or {}).get("facts", {}).get("us-gaap", {})
        fy_end = fiscal_year_end(gaap)

    row["CIK"] = f"{cik:010d}"
    row["SEC Filings"] = EDGAR_URL.format(cik=cik)
    if fy_end is None:
        return row

    row["Fiscal Year End"] = fy_end
    filed = []

    val, tag, f = revenue_at(gaap, fy_end, symbol)
    if val is not None:
        row["Revenue"], row["Revenue Tag"] = val, tag
    filed += f
    contract = fact_at(gaap, REVENUE_FALLBACK_TAGS[0], end=fy_end, units=USD, flow=True)
    if tag == "Revenues" and symbol not in REVENUES_CHECKED and contract and contract["val"] > 1.02 * val:
        warnings.append(f"{symbol}: contract revenue {contract['val']:,} exceeds Revenues {val:,}; check which is the total")

    val, tag, f = net_income_at(gaap, fy_end)
    if val is not None:
        row["Net Income"], row["Net Income Tag"] = val, tag
    filed += f

    for field, (tags, units) in FLOW_TAGS.items():
        val, _, f = first_at(gaap, tags, fy_end, units, flow=True)
        row[field] = "" if val is None else val
        filed.append(f)

    val, _, f = first_at(gaap, ["Assets"], fy_end, USD, flow=False)
    row["Total Assets"] = "" if val is None else val
    filed.append(f)

    val, tag, f = first_at(gaap, EQUITY_TAGS, fy_end, USD, flow=False)
    if val is not None:
        row["Stockholders Equity"], row["Equity Tag"] = val, tag
    filed.append(f)

    if row["Diluted Shares"] != "" and row["Diluted Shares"] < MIN_SHARES:
        warnings.append(f"{symbol}: diluted shares {row['Diluted Shares']} below {MIN_SHARES:,}; left blank")
        row["Diluted Shares"] = ""

    filed = [f for f in filed if f]
    row["10-K Filed"] = min(filed) if filed else ""

    if (date.today() - date.fromisoformat(fy_end)).days > STALE_DAYS:
        warnings.append(f"{symbol}: latest full fiscal year in 10-K data ends {fy_end}")
    if row["Revenue"] != "" and row["Net Income"] != "" and 0 < row["Revenue"] < row["Net Income"]:
        warnings.append(f"{symbol}: revenue {row['Revenue']:,} below net income {row['Net Income']:,}")
    return row


def main():
    with open("../data/constituents.csv", encoding="utf-8", newline="") as f:
        constituents = list(csv.DictReader(f))

    if not 480 <= len(constituents) <= 520:
        sys.exit(f"{len(constituents)} constituents read from Wikipedia; expected about 500")

    tickers = get_json(TICKERS_URL)
    time.sleep(PAUSE)
    cik_by_ticker = {t["ticker"].upper(): int(t["cik_str"]) for t in tickers.values()}

    rows, missing, warnings = [], [], []
    for i, c in enumerate(constituents, 1):
        symbol = c["Symbol"].strip()
        cik = cik_by_ticker.get(symbol.upper().replace(".", "-"))
        if cik is None:
            missing.append(symbol)
        rows.append(company_row(symbol, c["Name"], c["Sector"], cik, warnings))
        if i % 50 == 0:
            print(f"{i}/{len(constituents)}")

    with open("../data/constituents-financials.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    total = len(rows)
    filled = [r for r in rows if r["Fiscal Year End"]]
    coverage = {col: sum(1 for r in filled if r[col] != "") for col in ("Revenue", "Net Income", "Total Assets")}
    print(f"{total} companies; {len(filled)} with a 10-K fiscal year; " + "; ".join(f"{n} with {c}" for c, n in coverage.items()))
    if missing:
        print(f"No CIK for: {', '.join(missing)}")
    for w in warnings:
        print(f"WARNING {w}")
    no_rev = [r["Symbol"] for r in filled if r["Revenue"] == ""]
    no_ni = [r["Symbol"] for r in filled if r["Net Income"] == ""]
    if no_rev:
        print(f"No revenue: {', '.join(no_rev)}")
    if no_ni:
        print(f"No net income: {', '.join(no_ni)}")

    if len(filled) < 0.97 * total:
        sys.exit("Fewer than 97% of companies have 10-K data; check the SEC API")
    for col, n in coverage.items():
        if n < 0.97 * len(filled):
            sys.exit(f"{col} is filled for fewer than 97% of companies with 10-K data; check the tags")


if __name__ == "__main__":
    main()
