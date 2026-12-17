# 💰 Paid Ads AI Agents

### Google Ads and Meta Ads specialists as Claude skills, with free Python tools for PPC analysis

Built by **[Rahul Singh Rajput](https://github.com/Rahul09com)** · Senior Digital Marketing Manager · [Rahul09.com](https://rahul09.com)

![Agents](https://img.shields.io/badge/AI_Agents-2-6C2BD9?style=for-the-badge)
![Google Ads](https://img.shields.io/badge/Google_Ads-4285F4?style=for-the-badge&logo=googleads&logoColor=white)
![Meta Ads](https://img.shields.io/badge/Meta_Ads-0467DF?style=for-the-badge&logo=meta&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.8+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![No API keys](https://img.shields.io/badge/API_keys-not_needed-2EA44F?style=for-the-badge)

---

## 📌 What's inside

| Agent | Command | What it does | Tools |
|---|---|---|---|
| 🔎 [Google Ads Agent](google-ads-agent/) | `GOOGLE ADS START` | Audits accounts, finds wasted spend, builds Search and PMax campaigns, writes policy-safe RSAs, optimises weekly | `search_terms_analyzer.py` · `rsa_checker.py` · `budget_pacing_alert.js` |
| 📱 [Meta Ads Agent](meta-ads-agent/) | `META ADS START` | Audits tracking and structure, plans audiences and creatives, finds winners and fatigue, scales safely | `meta_ads_analyzer.py` · `meta_copy_checker.py` |

Each agent is a **Claude skill** (`SKILL.md`) with a complete expert workflow. The tools read the CSVs you export from Google Ads and Meta Ads Manager. Everything runs on the Python standard library: no installs, no API keys, no access to your ad account needed.

```mermaid
flowchart LR
    O([👤 Account owner]) --> G[🔎 Google Ads Agent<br/>search intent · keywords · RSAs]
    O --> M[📱 Meta Ads Agent<br/>creatives · audiences · scaling]
    G --> A1[Search terms analysis<br/>negatives + winners]
    G --> A2[RSA policy check]
    G --> A3[Budget pacing alerts]
    M --> B1[Winners · fatigue · budget moves]
    M --> B2[Ad copy policy check]
    A1 & A2 & A3 & B1 & B2 --> R[📊 Owner approves<br/>every change]
```

---

## 🔎 Google Ads Agent

**Audit areas:** conversion tracking · structure · match types · search terms · bidding vs. conversion volume · budgets and impression share · ads and assets · landing pages · targeting · Performance Max

### `search_terms_analyzer.py`: find wasted spend and new keywords
```bash
python google-ads-agent/scripts/search_terms_analyzer.py search_terms.csv --target-cpa 1000 --negatives negatives.txt
```
Reads the Search terms report exactly as Google Ads exports it and returns wasted spend, **negative keyword candidates** (n-gram analysis + irrelevant-intent words like *jobs, free, course, pdf*), **winners** to add as exact/phrase keywords and expensive converters.

<details><summary>Sample output</summary>

```text
Search terms: 10 · Cost: ₹20,390 · Conversions: 15 · CPA: ₹1,359
Wasted spend (0 conv.): ₹3,790 (19% of cost)

Negative keyword candidates     Winners: add as keywords
"free"   ₹2,230                 [seo audit services]          8 conv. · CPA ₹500
"jobs"   ₹1,260                 [technical seo audit agency]  3 conv. · CPA ₹867
"course" ₹300
```
</details>

### `rsa_checker.py`: Responsive Search Ad policy and strength check
```bash
python google-ads-agent/scripts/rsa_checker.py google-ads-agent/examples/rsa_example.txt
```
Enforces 30 / 90 / 15 character limits and Google editorial policy: no "!" in headlines, no excessive caps, no repeated punctuation or gimmicky symbols, no phone numbers. Flags duplicate headlines and estimates ad strength.

### `budget_pacing_alert.js`: Google Ads Script
Paste into **Google Ads > Tools > Scripts** and schedule daily. It is read-only and emails month-to-date spend, the projected month-end vs. budget, the recommended daily spend, and campaign alerts for spend spikes, conversion drops and zero-conversion days.

---

## 📱 Meta Ads Agent

**Audit areas:** Pixel + Conversions API · event match quality · structure and learning phase · audiences and exclusions · placements · creative volume, mix and fatigue · offer and landing page · attribution

### `meta_ads_analyzer.py`: winners, losers and budget moves
```bash
python meta-ads-agent/scripts/meta_ads_analyzer.py ads_export.csv --target-cpa 600 --target-roas 3
```
Works at ad, ad set or campaign level (detected automatically, any currency) and flags every row: **WINNER · NO RESULTS · HIGH CPA · LOW ROAS · FATIGUE · LOW CTR · HIGH CPM · LEARNING**, with the action for each and how much spend to move.

<details><summary>Sample output</summary>

```text
Spend: ₹35,000 · Results: 60 · Cost/result: ₹583 · ROAS: 3.54x
Spend on rows to cut or fix: ₹13,000 (37%) -> move to: UGC Testimonial v1, Reel Demo

| UGC Testimonial v1   | ₹12,000 | 30 | ₹400   | 4.50x | WINNER |
| Static Offer 20% off | ₹8,000  | 8  | ₹1,000 | 2.00x | HIGH CPA, LOW ROAS, FATIGUE, LOW CTR |
| Carousel Features    | ₹5,000  | 0  | -      | -     | NO RESULTS, LEARNING |
```
</details>

### `meta_copy_checker.py`: ad copy check before launch
```bash
python meta-ads-agent/scripts/meta_copy_checker.py meta-ads-agent/examples/meta_copy_example.txt
```
Checks the hook in the first 125 characters, headline (40 / best 27) and description (30) lengths, and **Meta Advertising Standards risks**: personal attributes ("Are you overweight?"), guaranteed results, before-after wording, engagement bait, sensational claims and regulated categories.

---

## 🚀 How to use

**As Claude skills:** add the `google-ads-agent/` or `meta-ads-agent/` folder as a skill in Claude and type `GOOGLE ADS START` or `META ADS START`. With the Windsor.ai connector the agents read live account data; without it, they work from your CSV exports.

**As standalone tools:**
```bash
git clone https://github.com/Rahul09com/paid-ads-ai-agents.git
cd paid-ads-ai-agents
python google-ads-agent/scripts/search_terms_analyzer.py your_search_terms.csv --target-cpa 500
```

---

## ✅ Principles

- **The owner approves every change:** the agents never change bids, budgets or campaigns without an explicit yes, and anything that raises spend needs the amount confirmed.
- **Real numbers only:** every metric comes from the account or an export, with its source; low-data conclusions are labelled.
- **Policy first:** Google Ads and Meta advertising policies, special ad categories and regulated industries (gambling/iGaming, finance, health, crypto) are checked before launch.

## 🔗 Related

- [SEO AI Agents](https://github.com/Rahul09com/seo-ai-agents): Technical, On-Page and Off-Page SEO
- [Social Media AI Team](https://github.com/Rahul09com/social-media-ai-team): 16-agent social media agency

## 📬 Contact

[![Website](https://img.shields.io/badge/Website-rahul09.com-6C2BD9?style=for-the-badge&logo=googlechrome&logoColor=white)](https://rahul09.com)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-rahulsingh--digital-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/rahulsingh-digital)
[![Email](https://img.shields.io/badge/Email-techsamad1032@gmail.com-D14836?style=for-the-badge&logo=gmail&logoColor=white)](mailto:techsamad1032@gmail.com)
