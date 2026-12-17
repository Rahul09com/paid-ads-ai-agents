#!/usr/bin/env python3
"""
Meta (Facebook / Instagram) ad copy checker - length, hook and policy risk check before launch.

Standard library only (Python 3.8+).

Input: a text file with sections. Separate multiple primary texts with a line containing only ---

    PRIMARY TEXTS:
    Tired of guessing why your blog gets no traffic?
    Get a free technical SEO audit with a clear fix list.
    ---
    3 SEO fixes that doubled our clients' traffic in 90 days. See the checklist.
    HEADLINES:
    Free SEO Audit for Your Blog
    Fix Your SEO in 7 Days
    DESCRIPTIONS:
    No credit card needed
    CTA: Learn More

Usage:
    python meta_copy_checker.py copy.txt

Checks:
    - Primary text: first 125 characters (shown before "See more") carry the hook and offer
    - Headline <= 40 characters (best <= 27 on mobile), description <= 30
    - Policy risk (Meta Advertising Standards): personal attributes ("Are you overweight?",
      "your debt"), guaranteed income / results, before-after and body shaming wording,
      sensational or misleading claims, engagement bait ("like and share to win")
    - Style: ALL CAPS words, emoji count, hashtag count, exclamation overuse, links in text
"""

import argparse
import re
import sys

PRIMARY_VISIBLE = 125
HEAD_MAX, HEAD_BEST = 40, 27
DESC_MAX = 30
CTAS = {"shop now", "learn more", "sign up", "book now", "contact us", "download", "get offer", "get quote",
        "subscribe", "apply now", "order now", "send message", "whatsapp", "call now", "watch more",
        "get started", "see menu", "listen now", "play game", "install now", "request time"}

ATTR_WORDS = (r"overweight|fat|obese|weight|diabet\w*|depress\w*|anxiety|cancer|disease|debt|bankrupt\w*|"
              r"credit score|broke|divorced?|single|gay|lesbian|christian|muslim|hindu|jewish|religion|race|"
              r"ethnic\w*|disabilit\w*|pregnan\w*|bald\w*|acne|skin problem|criminal record|unemployed|age \d+")
RULES = [
    ("HIGH", "Personal attribute - asserts or implies the viewer's health, finances, religion, etc.",
     re.compile(r"\b(are you|do you have|do you suffer|you are|you're|your)\b[^.?!\n]{0,40}\b(" + ATTR_WORDS + r")\b", re.I)),
    ("HIGH", "Guaranteed income / results claim",
     re.compile(r"\b(guarantee\w*|100% (results|success|returns?)|risk[- ]free returns?|get rich|"
                r"earn \S*\s?\d[\d,]*\s?(per|a|/)\s?(day|week|month)|double your money|passive income guaranteed)\b", re.I)),
    ("HIGH", "Body image / before-after wording",
     re.compile(r"\b(before (and|&) after|lose \d+\s?(kg|kgs|lbs|pounds) in|melt (belly )?fat|flat belly|"
                r"perfect body|ugly)\b", re.I)),
    ("MEDIUM", "Engagement bait",
     re.compile(r"\b(like (and|&) share|tag (a|your) friends?|share to win|comment yes|"
                r"like this post|vote by reacting)\b", re.I)),
    ("MEDIUM", "Sensational or shocking language",
     re.compile(r"\b(shocking|you won'?t believe|doctors hate|miracle|secret trick|one weird trick|"
                r"insane results)\b", re.I)),
    ("MEDIUM", "Regulated category - needs prior written permission / local rules (gambling, crypto, finance, health)",
     re.compile(r"\b(casino|betting|bet now|sports ?book|poker|slots?|lottery|crypto(currency)?|bitcoin|"
                r"forex|trading signals?|loan|weight loss pills?|prescription|cbd)\b", re.I)),
    ("LOW", "Superlative claim - be ready to prove it on the landing page",
     re.compile(r"\b(best in (the )?(world|india|town)|#1|number one|cheapest|lowest price ever)\b", re.I)),
    ("LOW", "Mentions Facebook/Instagram/Meta - follow Meta brand guidelines or remove",
     re.compile(r"\b(facebook|instagram|meta|whatsapp)\b(?! (page|account|business))", re.I)),
]
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2705\u274C]")
CAPS = re.compile(r"\b[A-Z]{4,}\b")
OK_CAPS = {"SEO", "FREE", "SALE", "INDIA", "AI", "EMI", "GST", "NEET", "UPSC", "ROI", "ROAS"}


def parse(text):
    data = {"primary": [], "headlines": [], "descriptions": [], "cta": ""}
    section, buf = None, []

    def flush():
        if section == "primary" and buf:
            t = "\n".join(buf).strip()
            if t:
                data["primary"].append(t)
        buf.clear()

    for line in text.splitlines():
        s = line.strip()
        up = s.upper()
        if up.startswith("PRIMARY TEXT"):
            flush(); section = "primary"; continue
        if up.startswith("HEADLINE"):
            flush(); section = "headlines"; continue
        if up.startswith("DESCRIPTION"):
            flush(); section = "descriptions"; continue
        if up.startswith("CTA:"):
            flush(); section = None; data["cta"] = s.split(":", 1)[1].strip(); continue
        if section == "primary":
            if s == "---":
                flush()
            else:
                buf.append(line.rstrip())
        elif section in ("headlines", "descriptions") and s:
            data[section].append(re.sub(r"^\s*(\d+[.)]|[-*•])\s*", "", s))
    flush()
    return data


def scan(text, where, out):
    for level, label, rx in RULES:
        m = rx.search(text)
        if m:
            out.append((level, where, f"{label}: \"{m.group(0)}\""))
    caps = [w for w in CAPS.findall(text) if w not in OK_CAPS]
    if caps:
        out.append(("LOW", where, f"ALL CAPS words ({', '.join(caps[:5])}) look spammy"))
    if text.count("!") > 2:
        out.append(("LOW", where, f"{text.count('!')} exclamation marks - tone it down"))
    em = len(EMOJI.findall(text))
    if em > 4:
        out.append(("LOW", where, f"{em} emojis - keep 1-3 that add meaning"))
    tags = re.findall(r"#\w+", text)
    if len(tags) > 3:
        out.append(("LOW", where, f"{len(tags)} hashtags - ads need 0-2"))


def check(d):
    issues = []
    if not d["primary"]:
        issues.append(("HIGH", "Primary text", "No primary text found"))
    for i, p in enumerate(d["primary"], 1):
        w = f"Primary text {i}"
        first = p.replace("\n", " ")[:PRIMARY_VISIBLE]
        if len(p) > PRIMARY_VISIBLE and not re.search(r"[?:.!]", first[:90]):
            issues.append(("MEDIUM", w, "No complete hook in the first ~90 characters - lead with the problem, result or offer"))
        if len(p) > 600:
            issues.append(("LOW", w, f"{len(p)} chars - long copy works for some offers; make sure line 1 still hooks"))
        if re.search(r"https?://|www\.", p):
            issues.append(("LOW", w, "URL in the text - use the website URL field and CTA button instead"))
        scan(p, w, issues)
    for i, h in enumerate(d["headlines"], 1):
        w = f"Headline {i}"
        if len(h) > HEAD_MAX:
            issues.append(("MEDIUM", w, f"{len(h)} chars - will be cut off (keep <= {HEAD_MAX}, best <= {HEAD_BEST})"))
        elif len(h) > HEAD_BEST:
            issues.append(("LOW", w, f"{len(h)} chars - may truncate on mobile feeds (best <= {HEAD_BEST})"))
        scan(h, w, issues)
    for i, s in enumerate(d["descriptions"], 1):
        w = f"Description {i}"
        if len(s) > DESC_MAX:
            issues.append(("LOW", w, f"{len(s)} chars - often hidden; keep <= {DESC_MAX}"))
        scan(s, w, issues)
    if d["cta"] and d["cta"].lower() not in CTAS:
        issues.append(("LOW", "CTA", f"\"{d['cta']}\" is not a standard Meta CTA button"))
    if not d["cta"]:
        issues.append(("LOW", "CTA", "No CTA button chosen (Learn More, Shop Now, Sign Up...)"))
    if len(d["primary"]) < 2 or len(d["headlines"]) < 2:
        issues.append(("LOW", "Testing", "Give 3-5 primary texts and 3-5 headlines so Meta can test variations"))
    return issues


def markdown(d, issues):
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    high = sum(1 for i in issues if i[0] == "HIGH")
    verdict = "Fix before launch (policy risk)" if high else (
        "Good to launch after small edits" if issues else "Ready to launch")
    L = ["# Meta Ad Copy Check", "", f"**Verdict:** {verdict} · HIGH: {high} · "
         f"MEDIUM: {sum(1 for i in issues if i[0] == 'MEDIUM')} · LOW: {sum(1 for i in issues if i[0] == 'LOW')}", ""]
    for i, p in enumerate(d["primary"], 1):
        vis = p.replace("\n", " ")
        L.append(f"**Primary text {i}** ({len(p)} chars) - visible before \"See more\": "
                 f"\"{vis[:PRIMARY_VISIBLE]}{'...' if len(vis) > PRIMARY_VISIBLE else ''}\"")
    if d["headlines"]:
        L += ["", "| Headline | Chars |", "|---|---|"] + [f"| {h} | {len(h)}/{HEAD_MAX} |" for h in d["headlines"]]
    if d["descriptions"]:
        L += ["", "| Description | Chars |", "|---|---|"] + [f"| {s} | {len(s)}/{DESC_MAX} |" for s in d["descriptions"]]
    L += ["", "## Issues"]
    if not issues:
        L.append("- None found.")
    for lvl, where, msg in sorted(issues, key=lambda x: order[x[0]]):
        L.append(f"- **{lvl}** · {where}: {msg}")
    L += ["", "> This is a pre-check, not Meta's review. Final approval is Meta's; regulated categories also "
              "need the right permissions and local legal compliance."]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="Meta ad copy checker")
    ap.add_argument("file", help="Text file with PRIMARY TEXTS:, HEADLINES:, DESCRIPTIONS:, CTA: sections")
    a = ap.parse_args()
    d = parse(open(a.file, encoding="utf-8").read())
    issues = check(d)
    print(markdown(d, issues))
    return 1 if any(i[0] == "HIGH" for i in issues) else 0


if __name__ == "__main__":
    sys.exit(main())
