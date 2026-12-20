# Methodology

This document describes the data sources, collection methods, and processing for each signal tracked by The Displacement Curve.

Six signals feed the composite score. The others are collected for context, or were
retired from the score, and are marked **not scored**. See
[Composite Displacement Index](#composite-displacement-index) for weights and anchors, and
[Known gaps](#known-gaps) for what the data can't yet support.

## General Principles

- All data comes from publicly available sources
- Collection scripts are open source and auditable
- Raw data is preserved alongside processed data
- All timestamps are UTC
- Historical data begins November 2022 (ChatGPT public release)

## Signal 1: Professional Services Employment

**Source:** Bureau of Labor Statistics (BLS) Current Employment Statistics (CES)
**URL:** https://www.bls.gov/ces/
**API:** BLS Public Data API v1
**Update Cadence:** Monthly (first Friday of each month)

### Series Tracked

| Series ID | Description |
|-----------|-------------|
| CES6054120001 | Accounting, Tax Preparation, Bookkeeping, Payroll Services |
| CES6054160001 | Management, Scientific, and Technical Consulting |
| CES6054110001 | Legal Services |
| CES6054150001 | Computer Systems Design and Related Services |
| CES6000000001 | Total Professional and Business Services (supersector 60) |

All series are seasonally adjusted "all employees, thousands". Before May
2026 the project used IDs starting with `55` (Financial Activities
supersector) and `50` (Information supersector), which returned either
empty results or the wrong sector entirely; the headline "Professional
Services Employment" number was tracking the Information supersector
(~3 million workers) rather than the much larger Professional and
Business Services supersector (~22 million workers). Verified against
FRED: CES6054120001, CES6054160001, CES6054150001, CES6000000001.

### Processing
- Raw BLS API responses saved to `data/bls/raw/`
- Employment numbers reported in thousands (BLS standard)
- Month-over-month and year-over-year changes computed
- Deviation from pre-COVID (February 2020) trend line calculated

### Interpretation
Employment in professional services is the foundational macro signal. Growth suggests displacement is early. Flat or declining employment alongside GDP growth suggests displacement is underway.

---

## Signal 2: AI Search Interest

**Source:** Google Trends
**Library:** pytrends
**Update Cadence:** Daily (rolling 7-day average)

### Search Terms

| Category | Terms |
|----------|-------|
| AI Adoption | "AI agent for accounting", "AI audit tool", "AI compliance software" |
| Disruption Anxiety | "AI replacing consultants", "AI replacing accountants", "AI replacing lawyers" |
| Upskilling | "AI certification accounting", "AI for CPAs", "prompt engineering for consultants" |
| Tool Adoption | "ChatGPT for audit", "Claude for accounting", "AI tax preparation" |

### Processing
- All terms indexed to baseline period (January 2023 = 100)
- 12-week rolling average applied to smooth weekly noise
- Category composites computed as simple average of constituent terms
- Geographic breakdown: US, UK, India

### Interpretation
Search interest is a proxy for collective awareness and behavior. Rising "AI replacing [profession]" searches indicate cultural awareness preceding behavioral change.

---

## Signal 3: Open Source AI Activity

**Source:** GitHub REST API
**Update Cadence:** Daily

### Topics Monitored

| Category | GitHub Topics |
|----------|--------------|
| AI Accounting | `ai-accounting`, `ai-audit`, `ai-bookkeeping` |
| AI Legal | `ai-legal`, `legal-ai`, `contract-analysis` |
| AI Compliance | `ai-compliance`, `regtech`, `ai-governance` |
| LLM Agents | `ai-agent`, `autonomous-agent` |
| AI Automation | `ai-automation`, `llm-workflow` |

### Metrics
- New repositories created per month
- Cumulative star count (adoption velocity)
- Contributor count (community investment)
- Fork count

### Interpretation
Open source activity is a leading indicator of commercial tooling. Developer activity in AI-for-professional-services predicts commercial products by 12-18 months.

---

## Signal 4: Revenue Per Employee and AI Revenue Reporting

**Source:** SEC EDGAR Company Facts (XBRL)
**Update Cadence:** Quarterly (following earnings releases)

### Firms Tracked

| Ticker | Firm | Sector |
|--------|------|--------|
| ACN | Accenture | IT Consulting |
| CTSH | Cognizant | IT Consulting |
| INFY | Infosys | IT Consulting |
| WIT | Wipro | IT Consulting |
| EPAM | EPAM Systems | IT Consulting |
| GLOB | Globant | IT Consulting |
| IT | Gartner | Advisory |
| BAH | Booz Allen Hamilton | Government Consulting |

### The Accenture Normalization Problem

Accenture dominates reported "AI revenue" in this cohort and frequently relabels existing digital/cloud services as AI-enabled. This creates a measurement challenge: are firms genuinely growing AI revenue, or relabeling existing work? We address this with the Relabeling Index.

### Relabeling Index

A ratio comparing a firm's reported AI revenue growth rate to its total revenue growth rate. An index of 1.0 means AI revenue grows at the same rate as total revenue (no signal). Values above 1.5 suggest genuine AI-specific growth. Values below 1.0 suggest relabeling may exceed actual new work.

### Metrics

- **AI Revenue ($M):** Total AI-attributed revenue across tracked firms
- **AI Revenue %:** AI revenue as a percentage of total revenue
- **Revenue Per Employee ($K):** Quarterly revenue divided by headcount (efficiency proxy)
- **Relabeling Index:** Ratio of AI rev growth to total rev growth

### What Is Actually Available

- **Revenue per employee is scored, and rests on one firm.** Only Booz Allen Hamilton
  tags headcount in XBRL, so this is a single-firm reading, not a sector average.
- **AI revenue and the Relabeling Index are not scored and currently have no data.**
  None of the tracked firms tags AI revenue separately in XBRL, so both fields are empty
  in every quarter. The definitions above describe the intended method.

### Interpretation

Rising AI revenue alongside flat or declining headcount is the core displacement signal. The relabeling index helps distinguish genuine AI-driven efficiency from marketing rebranding.

---

## Signal 5: SEC Workforce Disclosures

**Source:** SEC EDGAR 10-K Annual Reports, Item 1 (Human Capital)
**Update Cadence:** Quarterly (following 10-K/10-Q filings)

### Firms Tracked

| Ticker | Firm | Sector |
|--------|------|--------|
| ACN | Accenture | IT Consulting |
| CTSH | Cognizant | IT Consulting |
| INFY | Infosys | IT Consulting |
| WIT | Wipro | IT Consulting |
| EPAM | EPAM Systems | IT Consulting |
| GLOB | Globant | IT Consulting |
| IT | Gartner | Advisory |
| BAH | Booz Allen Hamilton | Government Consulting |
| KFRC | Kforce | Staffing |
| RHI | Robert Half | Staffing |
| MAN | ManpowerGroup | Staffing |

### Metrics

- **Headcount:** Total reported employees
- **YoY Change:** Year-over-year headcount change (%)
- **Contractor %:** Estimated contractor/contingent workforce as percentage of total
- **Revenue Per Employee ($K):** Annual revenue divided by headcount

### Interpretation

SEC filings provide the most reliable headcount data. Declining headcount at IT services firms while revenue grows indicates productivity gains (potentially AI-driven). Staffing firms (KFRC, RHI, MAN) serve as a canary — declining placements suggest reduced demand for human labor.

### Coverage Status

This signal is **not scored**. As of December 2026, only Booz Allen Hamilton has annual
headcount data in `data/sec/processed/workforce.json`; the other ten firms are empty.

As of May 2026, the staffing-firm canary panels (KFRC, RHI, MAN) carry empty
`annual` arrays in `data/sec/processed/workforce.json`. The 10-K collector has
not yet been pointed at those tickers. Until the canary is populated, treat
its absence as "no signal," not "no displacement" — the slot is reserved, not
disproved.

---

## Signal 5b: Corporate AI Layoff Attribution

**Source:** Public layoff announcements, 10-Q filings, post-announcement
financial disclosures.
**Update Cadence:** Event-driven.

### Why This Exists

Through 2025-2026, "AI" has become a load-bearing word in layoff press
releases. A December 2025 survey of 1,000 hiring managers found 59% admit they
emphasize AI in layoff announcements because it "plays better with
stakeholders" than admitting weak demand or over-hiring. Oxford Economics has
characterized the pattern as "convenient corporate fiction." Treating every
AI-attributed layoff as a displacement data point would import that
narrative noise directly into the composite.

This signal does not feed the composite. It flags layoff events on the
timeline with an **attribution quality** label, so readers can distinguish
narrative-led announcements from those corroborated by financial signals.

### Attribution Quality Categories

| Quality | Definition | Treatment |
|---------|------------|-----------|
| `validated` | AI cited AND ≥2 of: rising revenue per remaining employee, measurable internal AI usage data, prior AI-tied product disclosures in 10-Q, stock-price impact suggesting the market took it as real | Annotated on the curve; counts toward "displacement" reading |
| `marketing` | AI cited primarily in CEO memo / press release without corroborating financial disclosure | Annotated on the curve as a separate marker; does not count toward displacement reading |
| `mixed` | Some corroboration but layoff also overlaps with broader restructuring, sector headwinds, or a missed quarter | Annotated; treated as ambiguous |

### Worked Examples

**Coinbase — 2026-05-05 — `marketing`.** 700 layoffs (~14% of workforce).
CEO Brian Armstrong's 6:55 AM email framed the cut as becoming "lean, fast,
and AI-native" and was paired with a "tiny teams" / player-coach
restructuring. Crypto-sector headwinds and prior cost-cutting cycles at
Coinbase make AI an over-determined explanation. Scale AI's Jason Droege and
other observers explicitly flagged it as an "AI excuse" framing. No
disclosed internal AI usage metrics tied to the affected roles.

**Cloudflare — 2026-05-07/08 — `validated`.** 1,100 layoffs (~20% of
workforce); first mass layoff in the company's 16-year history.
Corroborating signals: (a) disclosed >600% increase in internal AI usage in
the prior three months with role-level mapping ("roles AI agents are already
performing"); (b) record-high revenue announced in the same earnings call,
ruling out demand collapse as the driver; (c) ~24% stock drop on the news,
indicating the market read the restructuring as substantive rather than
cosmetic; (d) CEO's stated expectation that headcount returns to growth in
2027 — consistent with a productivity step-change, not a demand cut.

### Method

Each layoff event is recorded in the `events` array of
`data/composite/displacement_index.json` with:

```
{
  "date": "YYYY-MM",
  "label": "<Company> -N (X%) ...",
  "type": "layoff",
  "attribution_quality": "validated" | "marketing" | "mixed"
}
```

### Interpretation

A rising count of `validated` layoffs at firms with **growing** revenue is
the cleanest direct evidence of displacement (productivity gain absorbed by
headcount reduction rather than reinvested in hiring). A rising count of
`marketing` layoffs is a signal about narrative, not labor — useful context
for why the discourse runs ahead of the BLS prints, but not evidence of
displacement on its own.

---

## Signal 6: VC Funding in AI Services

**Source:** SEC Form D filings (EDGAR full-text search)
**Update Cadence:** Monthly
**Status:** Not scored. Retired from the composite in the July 2026 audit.

EDGAR full-text search doesn't return offering amounts, so every quarter reported $0.0M
and the signal contributed nothing while its weight capped the achievable score. The
keyword classifier also matched the wrong kinds of companies. The data is still collected,
but it has no dashboard card and shouldn't be cited as a funding total.

### What It Measures

Capital flows into AI-native competitors to traditional professional services firms. Rising VC investment in AI-native audit, legal, consulting, compliance, and staffing startups signals investor conviction that these markets are ripe for disruption.

### Categories Tracked

| Category Key | Description |
|-------------|-------------|
| ai_audit | AI-Native Audit/Accounting startups |
| ai_legal | AI Legal Services startups |
| ai_consulting | AI Consulting/Strategy startups |
| ai_compliance | AI Compliance/Regulatory startups |
| ai_staffing | AI-Native Staffing startups |
| horizontal_ai | Horizontal AI Agents (cross-sector) |

### Metrics

- **Total Funding ($M):** Aggregate quarterly funding across all tracked categories
- **Deal Count:** Number of funding rounds per quarter
- **Cumulative Funding ($M):** Running total of all capital deployed
- **Category Breakdown:** Funding by vertical (stacked bar chart)

### Interpretation

Accelerating VC investment in AI-native professional services companies indicates smart money believes displacement is imminent. The category breakdown reveals which professional services verticals are attracting the most disruptive investment.

---

## Signal 7: Job Posting Trends

**Source:** BLS Job Openings and Labor Turnover Survey (JOLTS)
**Update Cadence:** Weekly check of a monthly series

### What It Measures

Demand for labor across Professional and Business Services, measured as total job openings.
It's a sector total and has no firm-level breakdown.

### Metrics

- **Openings Index:** Total openings in Professional & Business Services indexed to Nov 2022 = 1.0 (sourced from BLS JOLTS, `JTS540099000000000JOL`)
- **Total Postings Index:** Same value, scaled to baseline = 100, for chart-friendly display
- **Hires / Separations / Quits:** Raw JOLTS series for context

### A note on what this signal cannot measure

The METHODOLOGY originally described an "AI vs traditional postings ratio,"
but JOLTS does not publish an AI / non-AI breakdown of openings. The
underlying data is the total number of professional-services openings; a
true AI-vs-traditional breakdown would require a different source (Indeed
Hiring Lab text-keyword counts, LinkedIn Economic Graph, Lightcast, etc.).
Until such a source is added, this signal functions as a labor-demand
proxy: declining openings → softening demand for professional-services
labor, which is consistent with — but not direct evidence of — displacement.

The collector's output field is `openings_index`. Legacy data may still
carry the name `ai_to_traditional_ratio`; consumers read whichever is
present.

### Interpretation

Falling `openings_index` alongside flat or rising hires-to-openings rates
indicates demand softening (firms posting fewer roles but still filling
what they post). A demand softening that lingers across multiple quarters
is one of the canonical leading indicators of structural change in a
sector.

---

## Signal 8: Regulatory Guidance Cadence

**Source:** Federal Reserve, OCC, FDIC, CFPB, SEC, EU AI Act Framework, NIST AI RMF
**Update Cadence:** Quarterly

### Regulators Tracked

| Key | Regulator | Jurisdiction |
|-----|-----------|-------------|
| fed | Federal Reserve | US |
| occ | Office of the Comptroller of the Currency | US |
| fdic | Federal Deposit Insurance Corporation | US |
| cfpb | Consumer Financial Protection Bureau | US |
| sec | Securities and Exchange Commission | US |
| eu | EU AI Act | EU |
| nist | National Institute of Standards and Technology | US |

### Metrics

- **Document Count:** Total AI-related guidance documents issued per quarter per regulator
- **Enforcement Count:** Enforcement actions referencing AI per quarter
- **Guidance Count:** Non-enforcement guidance (frameworks, best practices, comment requests)
- **Cumulative Documents:** Running total across all regulators

### What the Score Uses

The composite uses documents issued **per quarter**, not the running total. The collector
reads live RSS feeds, which carry only recent items, so early quarters read zero because of
feed depth, not because regulators were silent.

### Interpretation

Accelerating regulatory output signals that AI displacement has become a policy concern. Early-stage regulatory activity (guidance, frameworks) suggests awareness. Enforcement actions indicate the regulatory posture is shifting from observation to intervention. A rapid increase in cumulative documents marks the transition from a permissive to a structured regulatory environment.

---

## Signal 9: The Apprenticeship Collapse

**Source:** Census ACS 1-year PUMS (American Community Survey public-use microdata)
**Update Cadence:** Annual (ACS 1-year releases each September; ~1-year lag)
**Status:** Not scored. Retired from the composite in the July 2026 audit until a newer
ACS release makes it a live series. Still shown on the dashboard.

### What It Measures

The one dimension every other signal here is blind to: the **age composition** of the
professional-services workforce. JOLTS (Signal 7) cannot break hiring down by level,
and BLS headcount (Signal 1) is an aggregate. But the core claim of the displacement
thesis — that AI eliminates the *junior* work first, thinning the entry tier that
produces tomorrow's seniors — shows up as a demographic shift: a falling share of
young workers in the field, and a rising median age.

This signal measures the **youth share of professional-services employment** — the
percentage of workers under 25 (and under 35) across the knowledge-work professional
services (legal; accounting/tax; computer-systems design; and management, scientific
& technical consulting). A thinning apprenticeship shows up as that share declining
while the workforce ages.

### Method

- Census ACS 1-year PUMS via the public API: person-level age (`AGEP`) and person
  weight (`PWGTP`) for the professional-services industry codes (`INDP` 7270, 7280,
  7380, 7390).
- Compute the PWGTP-weighted share under 25 and under 35, plus the weighted median age,
  for each year back to 2015.
- The derived value is **crossover-progress**: how far the under-25 share
  has fallen from its 2015–2019 baseline toward a 50%-of-baseline threshold (the point
  at which the entry tier has structurally halved). A near-flat series correctly reads
  close to 0.

### Interpretation

A falling youth share = the apprenticeship tier thinning, sector-wide. Through 2024 the
share is essentially flat (~6% under 25, ~30% under 35, median age ~43) — consistent
with the thesis timeline, which places the inflection later this decade. This signal
also powers the **Apprenticeship Inflection Distance** estimate (when the college-hire
job becomes the exception, not the norm). Its annual cadence and ~1-year lag make it a
lagging *confirmation* signal, not an early warning.

---

## Signal 10: Pricing Shift

**Source:** SEC EDGAR full-text search (10-K, 10-Q, and 20-F filings)
**Update Cadence:** Quarterly
**Status:** Not scored.

### What It Measures

Professional services has long priced people: hours, rates, and headcount. This signal
counts the companies that tell the SEC they price outcomes instead. A shift in what firms
sell should show up before a shift in how many people they employ.

### Method

1. Search for a fixed list of phrases: "outcome-based pricing," "outcome-based fees,"
   "outcome-based contracts," "outcome-based commercial models," "outcome-based billing,"
   and "results-as-a-service." Changing the list means re-collecting the whole history.
2. Drop filers in drug, device, and health-service industry codes. They use
   "outcome-based contracts" for rebates tied to patient results.
3. Extract the sentence around each match and look it up in a label ledger,
   `data/pricing/labels.json`. The ledger records the label and the reason for it.
4. Count distinct filers over the trailing 12 months, so companies that file once a year
   count in every quarter. Each filer counts once, under its strongest label.

A passage that isn't in the ledger is reported as `unreviewed` and never counted as
adoption. If any SEC request fails or returns an incomplete set, the run stops and the
previous data stays in place.

### Labels

| Label | Definition |
|-------|------------|
| `adopted` | The filer says it prices, or is paid, this way |
| `exploring` | The filer says it's introducing or moving toward it |
| `risk` | The filer names it as a risk or a market shift, without saying it prices this way itself |
| `noise` | Unrelated to how the filer prices its own work |

### Worked Example: Bairong

Bairong AI (HKEX: 6608) shows why "outcome-based" needs a label. It isn't in the counts,
because it files in Hong Kong rather than with the SEC. The company describes its pricing as
"Result as a Service," but its [interim filing for the first half of
2026](https://www.hkexnews.hk/listedco/listconews/sehk/2026/0831/2026083102419.pdf)
describes several models under that name: a fee per call completed without a human, a monthly
fee per deployed agent, and a share of completed transactions. Its AI contact-center business
earned RMB 165.8 million, up 52%, while group revenue fell 43% to RMB 914.3 million. The first
model is priced on outcomes. The second is close to a seat price. A company can be `adopted`
here and still sell mostly on other terms.

### Interpretation and Limits

- **It counts disclosure, not revenue.** Filers rarely say how much of their revenue is
  priced this way.
- **Outcome pricing predates generative AI.** Outsourcing firms such as ExlService and WNS
  already disclosed it in 2022. New adopters matter more than the level.
- **The counts are small.** One filer joining or leaving is visible. WNS, for example, left
  the trailing window in 2026 because it had no new filing in it.
- **The phrase list misses synonyms,** and companies that don't file with the SEC,
  including the Big Four and most consultancies, aren't covered.
- **Labels are a first pass** made with AI assistance and haven't had a human accuracy check.

### Conditions for Scoring

This signal stays out of the composite until all three hold: four consecutive quarterly
runs, a human check finding at least 90% of labels correct, and enough `adopted` filers
that one company can't move the reading materially.

---

## Composite Displacement Index

The composite combines six signals into a single score (0-100) for where professional
services stand on the displacement curve. The source of truth is
[`normalizers/composite_index.py`](normalizers/composite_index.py); a test fails if the
tables below stop matching it.

### Weights

| Signal | Key | Weight | Rationale |
|--------|-----|--------|-----------|
| Professional Services Employment | `employment` | 0.2941 | The definitive lagging indicator of displacement |
| Revenue Per Employee | `rev_per_employee` | 0.2353 | Efficiency gains preceding headcount reduction |
| Professional-Services Hiring | `job_ratio` | 0.1765 | Labor demand, measured by job openings |
| AI Search Interest | `trends` | 0.1176 | Cultural awareness and behavioral intent |
| Open Source AI Activity | `github` | 0.1176 | Developer tooling leading commercial products |
| Regulatory Guidance | `regulatory` | 0.0589 | Policy response to displacement concerns |

Not scored: SEC workforce disclosures, layoff attribution, VC funding, apprenticeship, and
pricing shift. VC funding (0.1275) and apprenticeship (0.15) were removed in the July 2026
audit, and the remaining weights were rescaled to sum to 1.0.

### Normalization

Each signal is scored against two **fixed anchors**: the value that means 0 and the value
that means 100. Values outside the anchors are clamped. Where the 0 anchor is higher than
the 100 anchor, a falling value raises the score.

| Key | Measure | Scores 0 | Scores 100 |
|-----|---------|----------|------------|
| `employment` | % change from November 2022 | 2.0 | -10.0 |
| `rev_per_employee` | Multiple of the November 2022 value | 1.0 | 1.5 |
| `job_ratio` | Openings index (November 2022 = 1.0) | 1.0 | 0.5 |
| `trends` | Google Trends 0-100 scale | 0.0 | 100.0 |
| `github` | New repositories per month | 0.0 | 5000.0 |
| `regulatory` | AI guidance documents per quarter | 0.0 | 20.0 |

The anchors are editorial judgments, not measurements, and are the most arguable numbers in
the project. Until July 2026 each signal was scaled to its own observed range, which
rewrote past scores whenever a new high or low arrived. Fixed anchors don't do that,
although a score can still change when a source revises its own history.

Signals that publish less often than monthly carry their latest value forward. The score
isn't published if a scored signal is missing, entirely zero, or too old.

### Phase Ranges

| Score Range | Phase | Description |
|-------------|-------|-------------|
| 0-25 | Pre-disruption | AI is a topic, not a force. Business as usual. |
| 26-50 | Productivity | AI is making firms more efficient. Employment stable or growing. |
| 51-75 | Erosion | Revenue per employee diverging from headcount. Job mix shifting. |
| 76-100 | Displacement | Employment declining. Funding pouring into replacements. |

### Caveats

- The composite index is a simplification. It compresses six distinct signals into a single number.
- Weight assignments are based on editorial judgment, not statistical optimization.
- Phase boundaries are fixed thresholds, not data-driven breakpoints.
- The index is designed for directional insight, not precision. A score of 42 vs 44 is noise. A score of 25 vs 50 is signal.

### Known Gaps

- **Revenue per employee** carries 23.5% of the score and rests on one firm, Booz Allen
  Hamilton.
- **Regulatory guidance** undercounts early quarters because its feeds hold only recent items.
- **Job openings** measure total demand. They can't separate AI-driven declines from a weak
  economy.
- **Apprenticeship** data ends in 2024, so the dashboard shows it as stale.
- **Pricing shift** labels haven't had a human accuracy check.

---

*Last updated: December 2026*
