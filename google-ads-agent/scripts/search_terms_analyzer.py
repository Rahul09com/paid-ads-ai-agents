#!/usr/bin/env python3
"""
Google Ads Search Terms Analyzer - finds wasted spend, negative keywords and new keyword winners.

Standard library only (Python 3.8+). Input: a Search terms report exported from Google Ads
(Insights & reports > Search terms > Download > CSV). Works with English column names such as
"Search term", "Match type", "Campaign", "Ad group", "Clicks", "Impr.", "Cost", "Conversions",
"Conv. value". Extra header lines and totals rows in the export are skipped automatically.

Usage:
    python search_terms_analyzer.py search_terms.csv --target-cpa 500
    python search_terms_analyzer.py search_terms.csv --target-cpa 25 --currency $ --out report.md --negatives negatives.txt

What it reports:
    - Account totals (cost, clicks, conversions, CPA, conversion rate, ROAS if value exists)
    - Wasted spend: search terms with spend and zero conversions
    - Negative keyword candidates: single words that only appear in non-converting terms
      (n-gram analysis) + common irrelevant-intent words (jobs, free, salary, ...)
    - Winners: converting search terms below target CPA, to add as exact/phrase keywords
    - Expensive converters: terms that convert but above target CPA (bid down / separate ad group)
"""

import argparse
import csv
import io
import re
import sys
from collections import defaultdict

IRRELEVANT_INTENT = {
    "free", "jobs", "job", "salary", "career", "careers", "vacancy", "vacancies", "hiring", "internship",
    "course", "courses", "training", "tutorial", "pdf", "download", "torrent", "crack", "cracked",
    "meaning", "definition", "wiki", "wikipedia", "reddit", "quora", "youtube", "diy", "used",
    "second hand", "cheap", "cheapest", "sample", "template", "example", "examples", "images", "png",
    "login", "sign in", "customer care", "complaint", "contact number",
}
STOPWORDS = {"a", "an", "the", "for", "in", "of", "to", "and", "or", "on", "with", "near", "me", "my",
             "is", "are", "best", "top", "how", "what", "which", "vs", "by", "at", "from", "i", "you"}
COLS = {
    "term": ["search term", "search terms", "query", "search query"],
    "match": ["match type", "search terms match type", "keyword match type"],
    "campaign": ["campaign"],
    "adgroup": ["ad group"],
    "clicks": ["clicks"],
    "impr": ["impr.", "impressions", "impr"],
    "cost": ["cost", "spend", "amount spent"],
    "conv": ["conversions", "conv.", "all conv."],
    "value": ["conv. value", "conversion value", "all conv. value", "total conv. value"],
    "added": ["added/excluded", "added / excluded", "status"],
}


def num(x):
    if x is None:
        return 0.0
    s = str(x).strip().replace(",", "").replace("%", "")
    s = re.sub(r"[^\d.\-]", "", s)
    try:
        return float(s) if s not in ("", "-", ".") else 0.0
    except ValueError:
        return 0.0


def load(path):
    raw = open(path, "rb").read()
    text = None
    for enc in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    lines = text.splitlines()
    # Google Ads exports start with a title line and a date-range line: find the real header.
    start = 0
    for i, line in enumerate(lines[:15]):
        low = line.lower()
        if ("search term" in low or "query" in low) and ("cost" in low or "clicks" in low):
            start = i
            break
    body = "\n".join(lines[start:])
    try:
        dialect = csv.Sniffer().sniff(body[:4000], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.DictReader(io.StringIO(body), dialect=dialect))
    if not rows:
        raise SystemExit("No rows found in the CSV.")
    header = {h.lower().strip(): h for h in rows[0].keys() if h}
    col = {}
    for key, names in COLS.items():
        for n in names:
            if n in header:
                col[key] = header[n]
                break
    if "term" not in col or "cost" not in col:
        raise SystemExit(f"Need at least 'Search term' and 'Cost' columns. Found: {list(rows[0].keys())}")
    data = []
    for r in rows:
        term = (r.get(col["term"]) or "").strip()
        if not term or term.lower().startswith(("total", "--")):
            continue
        data.append({
            "term": term.lower(),
            "match": (r.get(col.get("match", ""), "") or "").strip(),
            "campaign": (r.get(col.get("campaign", ""), "") or "").strip(),
            "adgroup": (r.get(col.get("adgroup", ""), "") or "").strip(),
            "clicks": num(r.get(col.get("clicks"))), "impr": num(r.get(col.get("impr"))),
            "cost": num(r.get(col["cost"])), "conv": num(r.get(col.get("conv"))),
            "value": num(r.get(col.get("value"))),
            "added": (r.get(col.get("added", ""), "") or "").strip().lower(),
        })
    return data, col


def analyze(data, target_cpa, min_spend):
    tot = defaultdict(float)
    for d in data:
        for k in ("clicks", "impr", "cost", "conv", "value"):
            tot[k] += d[k]
    acct_cpa = tot["cost"] / tot["conv"] if tot["conv"] else None
    tcpa = target_cpa or acct_cpa or 0
    min_spend = min_spend if min_spend is not None else (tcpa * 0.5 if tcpa else 0)

    wasted = sorted([d for d in data if d["conv"] == 0 and d["cost"] > 0], key=lambda d: -d["cost"])
    wasted_total = sum(d["cost"] for d in wasted)

    # n-gram analysis on words
    word_stats = defaultdict(lambda: {"cost": 0.0, "conv": 0.0, "clicks": 0.0, "terms": 0})
    for d in data:
        tokens = set(re.findall(r"[\w']+", d["term"]))
        bigrams = set(" ".join(p) for p in zip(d["term"].split(), d["term"].split()[1:]))
        for t in tokens | bigrams:
            if t in STOPWORDS or len(t) < 3 and t.isalpha():
                continue
            ws = word_stats[t]
            ws["cost"] += d["cost"]; ws["conv"] += d["conv"]; ws["clicks"] += d["clicks"]; ws["terms"] += 1
    neg_words = []
    for w, s in word_stats.items():
        if s["conv"] == 0 and s["cost"] >= max(min_spend, 0.01) and (s["terms"] >= 2 or w in IRRELEVANT_INTENT):
            neg_words.append((w, s))
        elif s["conv"] == 0 and w in IRRELEVANT_INTENT and s["cost"] > 0:
            neg_words.append((w, s))
    neg_words.sort(key=lambda x: (len(x[0].split()), -x[1]["cost"]))
    kept = []
    for w, s in neg_words:  # drop phrases already covered by a single-word negative
        if any(k in w.split() for k, _ in kept):
            continue
        kept.append((w, s))
    neg_words = sorted(kept, key=lambda x: -x[1]["cost"])
    covered = {w for w, _ in neg_words}

    neg_terms = [d for d in wasted if d["cost"] >= min_spend and d["added"] not in ("excluded",)
                 and not any(w in re.findall(r"[\w']+", d["term"]) or w in d["term"] and " " in w for w in covered)]

    winners = sorted([d for d in data if d["conv"] >= 1 and (not tcpa or d["cost"] / d["conv"] <= tcpa)
                      and d["added"] not in ("added",) and "exact" not in d["match"].lower()],
                     key=lambda d: (-d["conv"], d["cost"]))
    expensive = sorted([d for d in data if d["conv"] >= 1 and tcpa and d["cost"] / d["conv"] > tcpa * 1.3],
                       key=lambda d: -d["cost"])
    return {"tot": tot, "acct_cpa": acct_cpa, "tcpa": tcpa, "min_spend": min_spend,
            "wasted": wasted, "wasted_total": wasted_total, "neg_words": neg_words,
            "neg_terms": neg_terms, "winners": winners, "expensive": expensive, "n": len(data)}


def fmt(v, cur):
    return f"{cur}{v:,.2f}"


def report(a, cur):
    t = a["tot"]
    ctr = t["clicks"] / t["impr"] * 100 if t["impr"] else 0
    cvr = t["conv"] / t["clicks"] * 100 if t["clicks"] else 0
    L = ["# Google Ads Search Terms Analysis", "",
         f"**Search terms:** {a['n']} · **Cost:** {fmt(t['cost'], cur)} · **Clicks:** {t['clicks']:,.0f} · "
         f"**Conversions:** {t['conv']:,.1f}  ",
         f"**CTR:** {ctr:.2f}% · **Conv. rate:** {cvr:.2f}% · **CPA:** "
         f"{fmt(a['acct_cpa'], cur) if a['acct_cpa'] else 'n/a'}"
         + (f" · **ROAS:** {t['value'] / t['cost']:.2f}x" if t["value"] and t["cost"] else "") + "  ",
         f"**Target CPA used:** {fmt(a['tcpa'], cur) if a['tcpa'] else 'none'} · "
         f"**Wasted spend (0 conv.):** {fmt(a['wasted_total'], cur)} "
         f"({a['wasted_total'] / t['cost'] * 100 if t['cost'] else 0:.0f}% of cost)", ""]

    L += ["## 1. Negative keyword candidates (words / phrases)",
          "Words that appear only in non-converting search terms. Review each, then add as phrase/broad negatives.", "",
          "| Word | Terms | Clicks | Cost | Why |", "|---|---|---|---|---|"]
    for w, s in a["neg_words"][:30]:
        why = "irrelevant intent" if w in IRRELEVANT_INTENT else f"{s['terms']} terms, 0 conv."
        L.append(f"| {w} | {s['terms']} | {s['clicks']:.0f} | {fmt(s['cost'], cur)} | {why} |")
    if not a["neg_words"]:
        L.append("| - | - | - | - | none found |")

    L += ["", f"## 2. Wasted spend: search terms with 0 conversions (top 25 of {len(a['wasted'])})", "",
          "| Search term | Campaign / Ad group | Clicks | Cost |", "|---|---|---|---|"]
    for d in a["wasted"][:25]:
        L.append(f"| {d['term']} | {d['campaign']} / {d['adgroup']} | {d['clicks']:.0f} | {fmt(d['cost'], cur)} |")

    L += ["", "## 3. Winners: add as keywords",
          "Converting search terms at or below target CPA that are not yet exact-match keywords.", "",
          "| Search term | Conv. | CPA | Suggested keyword |", "|---|---|---|---|"]
    for d in a["winners"][:25]:
        L.append(f"| {d['term']} | {d['conv']:.1f} | {fmt(d['cost'] / d['conv'], cur)} | [{d['term']}] and \"{d['term']}\" |")
    if not a["winners"]:
        L.append("| - | - | - | none found |")

    if a["expensive"]:
        L += ["", "## 4. Expensive converters (CPA > 1.3x target)",
              "These convert but cost too much: lower bids, give them their own ad group with tighter ads, or improve the landing page.", "",
              "| Search term | Conv. | CPA | Cost |", "|---|---|---|---|"]
        for d in a["expensive"][:15]:
            L.append(f"| {d['term']} | {d['conv']:.1f} | {fmt(d['cost'] / d['conv'], cur)} | {fmt(d['cost'], cur)} |")

    L += ["", "> Check each negative against your offer before adding it: a word that looks irrelevant "
              "(for example \"cheap\" or \"course\") can be exactly what you sell."]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="Google Ads search terms analyzer")
    ap.add_argument("csv", help="Search terms report CSV exported from Google Ads")
    ap.add_argument("--target-cpa", type=float, default=None, help="Target cost per conversion (default: account CPA)")
    ap.add_argument("--min-spend", type=float, default=None, help="Min spend for a negative (default: 50%% of target CPA)")
    ap.add_argument("--currency", default="₹", help="Currency symbol for the report (default ₹)")
    ap.add_argument("--out", help="Write Markdown report to file")
    ap.add_argument("--negatives", help="Write negative keyword candidates (one per line, phrase match) to file")
    a = ap.parse_args()
    data, _ = load(a.csv)
    res = analyze(data, a.target_cpa, a.min_spend)
    rep = report(res, a.currency)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(rep)
        print(f"Report written to {a.out}")
    else:
        print(rep)
    if a.negatives:
        with open(a.negatives, "w", encoding="utf-8") as f:
            for w, _ in res["neg_words"]:
                f.write(f"\"{w}\"\n")
            for d in res["neg_terms"]:
                f.write(f"[{d['term']}]\n")
        print(f"Negative keyword candidates written to {a.negatives} (review before uploading)")


if __name__ == "__main__":
    sys.exit(main())
