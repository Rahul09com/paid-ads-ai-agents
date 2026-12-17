#!/usr/bin/env python3
"""
Meta Ads Performance Analyzer - finds winners, losers, creative fatigue and budget moves.

Standard library only (Python 3.8+). Input: a CSV exported from Meta Ads Manager
(Campaigns / Ad sets / Ads tab > Reports > Export table data > CSV). Column names such as
"Ad name", "Ad set name", "Campaign name", "Amount spent (INR)", "Impressions", "Reach",
"Frequency", "Link clicks", "Results", "Cost per result", "Purchases conversion value",
"Purchase ROAS (return on ad spend)", "Delivery" are detected automatically (any currency).

Usage:
    python meta_ads_analyzer.py ads_export.csv --target-cpa 300
    python meta_ads_analyzer.py ads_export.csv --target-roas 3 --currency $ --out meta-report.md --json meta.json

Flags per row (ad, ad set or campaign - detected from the columns):
    WINNER     results >= 3 and cost per result <= 80% of target (or of the median)  -> scale budget +20%
    NO RESULTS spend >= 2x target CPA (or 2x median) with 0 results                  -> pause / fix
    HIGH CPA   cost per result > 130% of target                                     -> fix or cut budget
    LOW ROAS   ROAS < target ROAS (when given)
    FATIGUE    frequency >= 3 and CTR below the median                               -> new creative
    LOW CTR    link CTR < 70% of the median and under 1%                             -> new hook / creative
    HIGH CPM   CPM > 150% of the median                                              -> audience / placement check
    LEARNING   delivery shows "Learning limited"                                     -> consolidate ad sets / budget
"""

import argparse
import csv
import io
import json
import re
import statistics
import sys

ALIASES = {
    "ad": ["ad name"],
    "adset": ["ad set name"],
    "campaign": ["campaign name"],
    "spend": ["amount spent", "spend", "amount spent (inr)", "amount spent (usd)"],
    "impr": ["impressions"],
    "reach": ["reach"],
    "freq": ["frequency"],
    "clicks": ["link clicks", "clicks (link)", "outbound clicks"],
    "all_clicks": ["clicks (all)"],
    "results": ["results", "purchases", "leads", "website purchases", "on-facebook leads"],
    "cpr": ["cost per result", "cost per results"],
    "value": ["purchases conversion value", "website purchases conversion value", "conversion value",
              "purchase conversion value"],
    "roas": ["purchase roas (return on ad spend)", "website purchase roas (return on ad spend)", "roas"],
    "delivery": ["delivery", "ad set delivery", "ad delivery", "campaign delivery"],
    "indicator": ["result indicator", "result type"],
}


def num(x):
    s = re.sub(r"[^\d.\-]", "", str(x or "").replace(",", ""))
    try:
        return float(s) if s not in ("", "-", ".") else 0.0
    except ValueError:
        return 0.0


def find_cols(headers):
    low = {h.lower().strip(): h for h in headers if h}
    col = {}
    for key, names in ALIASES.items():
        for n in names:
            for h_low, h in low.items():
                if h_low == n or (h_low.startswith(n) and key in ("spend", "cpr", "value", "roas")):
                    col.setdefault(key, h)
            if key in col:
                break
    return col


def load(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialect = csv.Sniffer().sniff(text[:4000], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.DictReader(io.StringIO(text), dialect=dialect))
    if not rows:
        raise SystemExit("CSV has no rows")
    col = find_cols(rows[0].keys())
    if "spend" not in col:
        raise SystemExit(f"No 'Amount spent' column found. Columns: {list(rows[0].keys())}")
    level = "ad" if "ad" in col else "adset" if "adset" in col else "campaign" if "campaign" in col else None
    if not level:
        raise SystemExit("Need an 'Ad name', 'Ad set name' or 'Campaign name' column")
    cur = ""
    m = re.search(r"\(([A-Z]{3})\)", col["spend"])
    if m:
        cur = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£", "AED": "AED "}.get(m.group(1), m.group(1) + " ")
    data = []
    for r in rows:
        name = (r.get(col[level]) or "").strip()
        if not name:
            continue
        d = {k: num(r.get(col[k])) for k in ("spend", "impr", "reach", "freq", "clicks", "all_clicks",
                                              "results", "cpr", "value", "roas") if k in col}
        d["name"] = name
        d["parent"] = " / ".join((r.get(col[k]) or "").strip() for k in ("campaign", "adset")
                                 if k in col and k != level)
        d["delivery"] = (r.get(col["delivery"]) or "").strip() if "delivery" in col else ""
        d["indicator"] = (r.get(col["indicator"]) or "").strip() if "indicator" in col else ""
        if not d.get("clicks") and d.get("all_clicks"):
            d["clicks"] = d["all_clicks"]
        imp = d.get("impr", 0)
        d["ctr"] = d.get("clicks", 0) / imp * 100 if imp else 0
        d["cpm"] = d["spend"] / imp * 1000 if imp else 0
        d["cpc"] = d["spend"] / d["clicks"] if d.get("clicks") else 0
        res = d.get("results", 0)
        d["cpa"] = d["spend"] / res if res else (d.get("cpr") or 0)
        if not d.get("roas") and d.get("value") and d["spend"]:
            d["roas"] = d["value"] / d["spend"]
        if not d.get("freq") and d.get("reach"):
            d["freq"] = imp / d["reach"]
        data.append(d)
    return data, col, level, cur


def med(vals):
    vals = [v for v in vals if v > 0]
    return statistics.median(vals) if vals else 0


def analyze(data, target_cpa, target_roas):
    spent = [d for d in data if d["spend"] > 0]
    tot = {k: sum(d.get(k, 0) for d in data) for k in ("spend", "impr", "clicks", "results", "value")}
    tot["cpa"] = tot["spend"] / tot["results"] if tot["results"] else 0
    tot["ctr"] = tot["clicks"] / tot["impr"] * 100 if tot["impr"] else 0
    tot["cpm"] = tot["spend"] / tot["impr"] * 1000 if tot["impr"] else 0
    tot["roas"] = tot["value"] / tot["spend"] if tot["value"] and tot["spend"] else 0
    m_ctr = med([d["ctr"] for d in spent])
    m_cpm = med([d["cpm"] for d in spent])
    m_cpa = med([d["cpa"] for d in spent if d.get("results")])
    ref_cpa = target_cpa or m_cpa or tot["cpa"]

    for d in data:
        f = []
        res, cpa = d.get("results", 0), d["cpa"]
        if ref_cpa:
            if res >= 3 and cpa <= ref_cpa * 0.8 and (not target_roas or d.get("roas", 0) >= target_roas):
                f.append("WINNER")
            if res == 0 and d["spend"] >= ref_cpa * 2:
                f.append("NO RESULTS")
            elif res >= 1 and target_cpa and cpa > target_cpa * 1.3:
                f.append("HIGH CPA")
            elif res >= 1 and not target_cpa and cpa > ref_cpa * 1.5:
                f.append("HIGH CPA")
        if target_roas and d.get("value") is not None and d["spend"] > 0 and d.get("roas", 0) < target_roas:
            f.append("LOW ROAS")
        if d.get("freq", 0) >= 3 and m_ctr and d["ctr"] < m_ctr:
            f.append("FATIGUE")
        if m_ctr and d["impr"] >= 1000 and d["ctr"] < m_ctr * 0.7 and d["ctr"] < 1:
            f.append("LOW CTR")
        if m_cpm and d["cpm"] > m_cpm * 1.5 and d["impr"] >= 1000:
            f.append("HIGH CPM")
        if "learning limited" in d["delivery"].lower():
            f.append("LEARNING")
        d["flags"] = f

    winners = sorted([d for d in data if "WINNER" in d["flags"]], key=lambda d: d["cpa"])
    cut = sorted([d for d in data if "NO RESULTS" in d["flags"] or "HIGH CPA" in d["flags"]],
                 key=lambda d: -d["spend"])
    free_budget = sum(d["spend"] for d in cut)
    return {"tot": tot, "m_ctr": m_ctr, "m_cpm": m_cpm, "m_cpa": m_cpa, "ref_cpa": ref_cpa,
            "winners": winners, "cut": cut, "free": free_budget, "data": data}


ACTIONS = {
    "WINNER": "Scale: raise budget ~20% every 3-4 days while CPA holds; duplicate the angle into new creatives",
    "NO RESULTS": "Pause, or fix the offer/landing page/event before spending more",
    "HIGH CPA": "Cut budget or pause the weakest ads inside it; test a new hook",
    "LOW ROAS": "Check AOV, offer and audience; move budget to higher-ROAS rows",
    "FATIGUE": "Refresh creative (new hook, format or first 3 seconds); widen the audience",
    "LOW CTR": "New hook / thumbnail / first line; check creative-audience fit",
    "HIGH CPM": "Check audience size, placements and overlap; try Advantage+ placements",
    "LEARNING": "Consolidate ad sets or raise budget so each gets ~50 results a week",
}


def report(a, level, cur, target_cpa, target_roas):
    t = a["tot"]
    lv = {"ad": "Ad", "adset": "Ad set", "campaign": "Campaign"}[level]
    L = ["# Meta Ads Performance Analysis", "",
         f"**Level:** {lv}s ({len(a['data'])} rows) · **Spend:** {cur}{t['spend']:,.0f} · "
         f"**Results:** {t['results']:,.0f} · **Cost/result:** {cur}{t['cpa']:,.2f}  ",
         f"**Link CTR:** {t['ctr']:.2f}% · **CPM:** {cur}{t['cpm']:,.2f}"
         + (f" · **ROAS:** {t['roas']:.2f}x" if t["roas"] else "") + "  ",
         ((f"**Benchmarks used:** target CPA {cur}{target_cpa:,.2f}" if target_cpa else
           f"**Benchmarks used:** median cost/result {cur}{a['m_cpa']:,.2f} (no target given)")
          + (f" · target ROAS {target_roas}x" if target_roas else "")
          + f" · median CTR {a['m_ctr']:.2f}% · median CPM {cur}{a['m_cpm']:,.2f}"), ""]

    L += ["## Budget moves",
          f"- Spend on rows to cut or fix: **{cur}{a['free']:,.0f}** "
          f"({a['free'] / t['spend'] * 100 if t['spend'] else 0:.0f}% of spend)"]
    if a["winners"]:
        L.append("- Move it gradually to the winners: " + ", ".join(w["name"] for w in a["winners"][:5]))
    else:
        L.append("- No clear winners yet: test new creatives/audiences before scaling")
    L += ["", f"## {lv}s by spend", "",
          f"| {lv} | Spend | Results | Cost/result | CTR | CPM | Freq. | ROAS | Flags |",
          "|---|---|---|---|---|---|---|---|---|"]
    for d in sorted(a["data"], key=lambda d: -d["spend"])[:40]:
        L.append(f"| {d['name']} | {cur}{d['spend']:,.0f} | {d.get('results', 0):,.0f} | "
                 f"{cur + format(d['cpa'], ',.2f') if d['cpa'] else '-'} | {d['ctr']:.2f}% | {cur}{d['cpm']:,.0f} | "
                 f"{d.get('freq', 0):.1f} | {format(d['roas'], '.2f') + 'x' if d.get('roas') else '-'} | "
                 f"{', '.join(d['flags']) or 'OK'} |")
    used = sorted({f for d in a["data"] for f in d["flags"]})
    if used:
        L += ["", "## What to do"]
        for f in used:
            names = [d["name"] for d in a["data"] if f in d["flags"]]
            L.append(f"- **{f}** ({len(names)}): {ACTIONS[f]}. _{', '.join(names[:6])}"
                     f"{'...' if len(names) > 6 else ''}_")
    L += ["", "> Judge rows with few results carefully: under ~10 results the difference between two "
              "rows can be chance. Change budgets by about 20% at a time to avoid restarting learning."]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="Meta Ads performance analyzer (Ads Manager CSV export)")
    ap.add_argument("csv", help="Ads Manager export (ads, ad sets or campaigns)")
    ap.add_argument("--target-cpa", type=float, default=None, help="Target cost per result")
    ap.add_argument("--target-roas", type=float, default=None, help="Target purchase ROAS, e.g. 3")
    ap.add_argument("--currency", default=None, help="Currency symbol (default: read from the export)")
    ap.add_argument("--out", help="Write Markdown report to file")
    ap.add_argument("--json", help="Write JSON result to file")
    a = ap.parse_args()
    data, col, level, cur = load(a.csv)
    cur = a.currency if a.currency is not None else (cur or "")
    res = analyze(data, a.target_cpa, a.target_roas)
    rep = report(res, level, cur, a.target_cpa, a.target_roas)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(rep)
        print(f"Report written to {a.out}")
    else:
        print(rep)
    if a.json:
        json.dump({"level": level, "totals": res["tot"], "rows": res["data"]},
                  open(a.json, "w", encoding="utf-8"), indent=2, ensure_ascii=False)


if __name__ == "__main__":
    sys.exit(main())
