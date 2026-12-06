import csv


def generate():
    rows = []
    with open("../data/constituents-financials.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            try:
                revenue = float(row["Revenue"])
                net_income = float(row["Net Income"])
            except (KeyError, ValueError):
                continue
            if revenue <= 0:
                continue
            margin = 100 * net_income / revenue
            if not -100 <= margin <= 100:
                continue
            rows.append(
                {
                    "company": row["Name"],
                    "sector": row["Sector"],
                    "revenue_b": round(revenue / 1e9, 2),
                    "net_margin_pct": round(margin, 1),
                    "fiscal_year_end": row["Fiscal Year End"],
                }
            )

    with open("../data/scatter-data.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["company", "sector", "revenue_b", "net_margin_pct", "fiscal_year_end"]
        )
        writer.writeheader()
        writer.writerows(rows)
    print(f"scatter-data.csv written with {len(rows)} rows")


if __name__ == "__main__":
    generate()
