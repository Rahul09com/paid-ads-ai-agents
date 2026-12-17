#!/usr/bin/env python3
"""
Responsive Search Ad (RSA) checker - validates Google Ads ad copy before upload.

Standard library only (Python 3.8+).

Input: a plain-text file in this format (sections can be in any order):

    KEYWORDS: seo audit, technical seo audit
    FINAL URL: https://example.com/seo-audit
    PATH: seo / audit
    HEADLINES:
    Free Technical SEO Audit
    SEO Audit in 48 Hours
    ...
    DESCRIPTIONS:
    Get a full technical SEO audit with a fix list your developer can use. Book today.
    ...

Usage:
    python rsa_checker.py ad.txt
    python rsa_checker.py ad.txt --json result.json

Checks (Google Ads limits and editorial policy):
    - 3-15 headlines, each <= 30 characters; 2-4 descriptions, each <= 90; display paths <= 15
    - No "!" in headlines, at most one "!" per description, no repeated punctuation ("!!", "??")
    - No excessive capitals (FREE, BUY NOW), no gimmicky symbols, no phone numbers in ad text
    - Duplicate or near-duplicate headlines (hurts ad strength)
    - Keyword coverage, call to action, numbers / offers, benefit variety -> ad strength estimate
"""

import argparse
import json
import re
import sys
import urllib.parse

H_MAX, D_MAX, P_MAX = 30, 90, 15
CTA = re.compile(r"\b(get|buy|shop|book|call|order|start|try|claim|download|sign up|join|request|"
                 r"contact|apply|learn|discover|save|grab|enrol|enroll|schedule|explore)\b", re.I)
GIMMICK = re.compile(r"[★☆✓✔✗➤►▶◆●■♥❤€£$%]{2,}|[!?]{2,}|\.{2,}|(\*{1,})")
PHONE = re.compile(r"(\+?\d[\d\s\-]{8,}\d)")
CAPS_WORD = re.compile(r"\b[A-Z]{4,}\b")
ALLOWED_CAPS = {"SEO", "SEM", "PPC", "USA", "INDIA", "AI", "API", "CRM", "SAAS", "B2B", "B2C", "ROI", "ROAS",
                "CPA", "GST", "EMI", "NEET", "JEE", "UPSC", "MBA", "HTML", "CSS", "PHP", "SQL", "AWS", "GA4"}


def parse(text):
    data = {"headlines": [], "descriptions": [], "keywords": [], "path": [], "final_url": ""}
    section = None
    for raw in text.splitlines():
        line = raw.rstrip("\n")
        s = line.strip()
        up = s.upper()
        if not s:
            continue
        if up.startswith("KEYWORDS:"):
            data["keywords"] = [k.strip().lower() for k in s.split(":", 1)[1].split(",") if k.strip()]
            section = None
        elif up.startswith("FINAL URL:"):
            data["final_url"] = s.split(":", 1)[1].strip()
            section = None
        elif up.startswith("PATH:"):
            data["path"] = [p.strip() for p in s.split(":", 1)[1].split("/") if p.strip()]
            section = None
        elif up.startswith("HEADLINES"):
            section = "headlines"
        elif up.startswith("DESCRIPTIONS"):
            section = "descriptions"
        elif section:
            data[section].append(re.sub(r"^\s*(\d+[.)]|[-*•])\s*", "", line).strip())
    return data


def norm(s):
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def check(ad):
    issues, notes = [], []

    def err(where, msg):
        issues.append({"level": "ERROR", "where": where, "msg": msg})

    def warn(where, msg):
        issues.append({"level": "WARN", "where": where, "msg": msg})

    H, D = ad["headlines"], ad["descriptions"]
    if len(H) < 3:
        err("Headlines", f"Only {len(H)} headlines - minimum 3, aim for 10-15")
    elif len(H) > 15:
        err("Headlines", f"{len(H)} headlines - maximum 15")
    elif len(H) < 10:
        warn("Headlines", f"{len(H)} headlines - add more (10-15) for better Ad Strength")
    if len(D) < 2:
        err("Descriptions", f"Only {len(D)} descriptions - minimum 2, aim for 4")
    elif len(D) > 4:
        err("Descriptions", f"{len(D)} descriptions - maximum 4")
    elif len(D) < 4:
        warn("Descriptions", f"{len(D)} descriptions - use all 4")

    def common(text, where, max_len, kind):
        if len(text) > max_len:
            err(where, f"{len(text)} chars (max {max_len}): \"{text}\"")
        if GIMMICK.search(text):
            err(where, f"Gimmicky or repeated punctuation/symbols: \"{text}\"")
        caps = [w for w in CAPS_WORD.findall(text) if w not in ALLOWED_CAPS]
        if caps:
            err(where, f"Excessive capitalisation ({', '.join(caps)}) is disapproved: \"{text}\"")
        if PHONE.search(text):
            err(where, "Phone number in ad text - use a call asset instead")
        if re.search(r"\s{2,}", text) or re.search(r"\s[,.!?]", text):
            warn(where, f"Spacing problem: \"{text}\"")
        if kind == "headline" and "!" in text:
            err(where, "Exclamation marks are not allowed in headlines")
        if kind == "description" and text.count("!") > 1:
            err(where, "Only one exclamation mark is allowed per description")
        if re.search(r"\b(click here|best ever|#1|number one|guaranteed?|100%)\b", text, re.I):
            warn(where, "Superlative/claim needs proof on the landing page (or avoid it)")

    for i, h in enumerate(H, 1):
        common(h, f"Headline {i}", H_MAX, "headline")
    for i, d in enumerate(D, 1):
        common(d, f"Description {i}", D_MAX, "description")
        if len(d) < 60:
            warn(f"Description {i}", f"Only {len(d)} chars - use more of the 90 available")
    for i, p in enumerate(ad["path"], 1):
        if len(p) > P_MAX:
            err(f"Path {i}", f"{len(p)} chars (max {P_MAX})")
        if " " in p:
            warn(f"Path {i}", "Use hyphens instead of spaces in display paths")
    if len(ad["path"]) > 2:
        err("Path", "Maximum 2 display path fields")

    seen = {}
    for i, h in enumerate(H, 1):
        n = norm(h)
        if n in seen:
            err(f"Headline {i}", f"Duplicate of headline {seen[n]}")
        else:
            seen[n] = i
    words = [set(norm(h).split()) for h in H]
    for i in range(len(H)):
        for j in range(i + 1, len(H)):
            if words[i] and words[j] and len(words[i] & words[j]) / max(1, len(words[i] | words[j])) >= 0.75 \
                    and norm(H[i]) != norm(H[j]):
                warn(f"Headlines {i + 1}/{j + 1}", "Very similar - make them say different things")

    # Ad strength style signals
    score = 0
    kw = ad["keywords"]
    kw_heads = sum(1 for h in H if any(k in h.lower() for k in kw)) if kw else 0
    if kw:
        if kw_heads >= 3:
            score += 25
        elif kw_heads >= 1:
            score += 12; warn("Keywords", f"Only {kw_heads} headline(s) contain a keyword - aim for 3+")
        else:
            warn("Keywords", "No headline contains a target keyword")
        if not any(any(k in d.lower() for k in kw) for d in D):
            warn("Keywords", "No description contains a target keyword")
        else:
            score += 5
    else:
        notes.append("Add a KEYWORDS: line to check keyword coverage.")
    cta_n = sum(1 for t in H + D if CTA.search(t))
    score += 15 if cta_n >= 2 else 7 if cta_n else 0
    if not cta_n:
        warn("Call to action", "No call to action (Get, Book, Call, Shop, Start...)")
    num_n = sum(1 for t in H + D if re.search(r"\d", t))
    score += 10 if num_n >= 2 else 5 if num_n else 0
    if not num_n:
        warn("Specifics", "No numbers (price, %, time, years, reviews) - specifics lift CTR")
    score += min(25, len(H) * 25 // 15)
    score += min(10, len(D) * 10 // 4)
    long_h = sum(1 for h in H if len(h) >= 20)
    score += 10 if long_h >= len(H) // 2 else 5
    errors = sum(1 for i in issues if i["level"] == "ERROR")
    score = max(0, score - errors * 5)
    strength = "Excellent" if score >= 85 else "Good" if score >= 65 else "Average" if score >= 45 else "Poor"

    if ad["final_url"]:
        p = urllib.parse.urlsplit(ad["final_url"])
        if p.scheme != "https":
            warn("Final URL", "Use an https:// landing page")
    return {"headlines": H, "descriptions": D, "path": ad["path"], "keywords": kw,
            "issues": issues, "notes": notes, "score": score, "strength_estimate": strength,
            "errors": errors, "warnings": sum(1 for i in issues if i["level"] == "WARN")}


def markdown(r):
    L = ["# RSA Check", "",
         f"**Ad strength estimate:** {r['strength_estimate']} ({r['score']}/100) · "
         f"**Errors:** {r['errors']} · **Warnings:** {r['warnings']}", "",
         "_Estimate only - Google's own Ad Strength also uses keyword and account data._", "",
         "| # | Headline | Chars |", "|---|---|---|"]
    for i, h in enumerate(r["headlines"], 1):
        flag = " ❌" if len(h) > H_MAX else ""
        L.append(f"| {i} | {h} | {len(h)}/{H_MAX}{flag} |")
    L += ["", "| # | Description | Chars |", "|---|---|---|"]
    for i, d in enumerate(r["descriptions"], 1):
        flag = " ❌" if len(d) > D_MAX else ""
        L.append(f"| {i} | {d} | {len(d)}/{D_MAX}{flag} |")
    if r["path"]:
        L += ["", "**Display path:** /" + "/".join(r["path"])]
    L += ["", "## Issues"]
    if not r["issues"]:
        L.append("- None. Ready to upload.")
    for i in sorted(r["issues"], key=lambda x: x["level"]):
        L.append(f"- **{i['level']}** · {i['where']}: {i['msg']}")
    for n in r["notes"]:
        L.append(f"- NOTE: {n}")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="Google Ads RSA checker")
    ap.add_argument("file", help="Text file with KEYWORDS:, PATH:, HEADLINES: and DESCRIPTIONS: sections")
    ap.add_argument("--json", help="Write result as JSON")
    a = ap.parse_args()
    ad = parse(open(a.file, encoding="utf-8").read())
    r = check(ad)
    print(markdown(r))
    if a.json:
        json.dump(r, open(a.json, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    return 1 if r["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
