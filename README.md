<a className="gh-badge" href="https://datahub.io/core/s-and-p-500-companies-financials"><img src="https://badgen.net/badge/icon/View%20on%20datahub.io/orange?icon=https://datahub.io/datahub-cube-badge-icon.svg&label&scale=1.25" alt="badge" /></a>

S&P 500 companies made more than $2.3 trillion in profit in their latest financial year, 13 cents on every dollar of revenue, and ten of them made nearly two-fifths of it. Revenue, profit, assets, cash flow and earnings per share for almost every company in the index, from their annual 10-K filings with the US Securities and Exchange Commission. The S&P 500 is a free-float, capitalization-weighted index of about 500 large publicly listed US companies.

## Stories from this data

- [iPhone sales by year: how it became half of Apple](https://datahub.io/blog/iphone-half-of-apple): Apple sold 125 million iPhones in fiscal 2012 and 231 million in 2015, and stopped giving the number after 2018. The money kept coming: a record $254 billion in fiscal 2026. That is 53% of Apple's sales, down from two-thirds in 2015.

## Data

* Company list: `data/constituents.csv`, extracted from Wikipedia's [List of S&P 500 companies][sp-list].
* Financials: `data/constituents-financials.csv`, one row per company, from [SEC EDGAR][edgar] company facts (the XBRL data companies file with their reports): revenue, operating income, net income, diluted EPS, total assets, stockholders' equity, operating cash flow and diluted share count, for the latest fiscal year with a 10-K.
* Chart data: `data/scatter-data.csv`, revenue and net margin per company (derived from the financials).

Notes:

* All amounts are in USD, as filed. `Fiscal Year End` says which year a row covers; fiscal years end in different months for different companies.
* Companies tag the same item in different ways, so `Revenue Tag`, `Net Income Tag` and `Equity Tag` say where each figure came from. Revenue is the reported total (`Revenues`) where there is one, and otherwise, for most companies, revenue from contracts with customers (the line most companies use for total sales); for banks it is net interest income plus noninterest income, for utilities regulated and unregulated operating revenue, for brokers and card issuers total net revenue. Compare revenue across industries with care.
* A blank means the figure was not found under the tags this dataset reads (for example operating income at most banks and insurers). Values are never estimated.
* A few rows can be a year or more behind: when a company changes its fiscal year, or when its newest 10-K is not yet in the SEC's company-facts data. In December 2026 Clorox showed the year to June 2025, though it had filed a 10-K for the year to June 2026. Check `Fiscal Year End`.
* `Diluted Shares` is the weighted-average diluted share count for the fiscal year, the figure behind diluted EPS.
* Companies with two listed share classes (GOOGL/GOOG, FOXA/FOX, NWSA/NWS) have one row per ticker with the same figures. Drop duplicates by `CIK` before adding up.
* Market data (share prices, market capitalisation, P/E) is not included.

[sp-list]: https://en.wikipedia.org/wiki/List_of_S%26P_500_companies
[edgar]: https://www.sec.gov/search-filings/edgar-application-programming-interfaces

*Note*: For aggregate S&P 500 data (dividends, earnings, etc), see the [Standard and Poor's 500 Dataset][shiller].

[shiller]: https://datahub.io/core/s-and-p-500

### Preparation

A GitHub Action runs weekly: it refreshes the company list from Wikipedia, then reads each company's facts from SEC EDGAR (at most a few requests a second, with a contact address, as SEC asks). To run it yourself, see the [scripts README](https://github.com/datasets/s-and-p-500-companies-financials/blob/main/scripts/README.md); set `SEC_USER_AGENT` to your own name and email first.

## Changes

* **December 2026:** the financials now come from companies' 10-K filings on SEC EDGAR and are updated weekly. The price-based columns (Price, Price/Earnings, Dividend Yield, Earnings/Share, 52 Week Low, 52 Week High, Market Cap, EBITDA, Price/Sales, Price/Book) are no longer included. The last version with them is commit [297cfd4](https://github.com/datasets/s-and-p-500-companies-financials/tree/297cfd4).

## General Financial Notes

Publicly listed US companies are obliged to file various reports on a regular basis
with the SEC. Of these 2 types are of especial interest to investors and others
interested in their finances and business. These are:

* 10-K = Annual Report
* 10-Q = Quarterly report

## License

The financial figures come from filings with the SEC, which are public. The company list (symbol, name and sector) is derived from Wikipedia, whose text is available under the [Creative Commons Attribution-ShareAlike 4.0 License][ccbysa], so the dataset as a whole is licensed under the same terms. When you reuse it, credit Wikipedia's "List of S&P 500 companies" and SEC EDGAR. All code is licensed under the MIT/BSD license.

[ccbysa]: https://creativecommons.org/licenses/by-sa/4.0/

## Trademark

S&P 500® is a trademark of S&P Dow Jones Indices LLC. DataHub is not affiliated with, sponsored by or endorsed by S&P Dow Jones Indices LLC.
