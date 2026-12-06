# Quick Start — Campaign Comment Insights

WEFRA LIFE Junior Software Developer Case Study

## 1. Requirements

- Python 3.11
- Internet connection for dependency installation and fresh external API requests
- Gemini API key only for new LLM classifications

SQLite is included with Python. No separate database server is required.

## 2. Installation

Open a terminal in the project directory and create a virtual environment:

```bash
python -m venv .venv
```

Activate it on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

On Linux or macOS:

```bash
source .venv/bin/activate
```

Install and check the dependencies:

```bash
python -m pip install -r requirements.txt
python -m pip check
```

## 3. Demo Mode — Recommended for Initial Review

The intended submission includes a processed SQLite database named `campaigns.db` and the required classification CSV in `output/classified_comments.csv`. Both files should be present in the submitted repository.

No Gemini API key is required to inspect existing results.

Start the dashboard:

```bash
python -m streamlit run dashboard.py
```

Open http://127.0.0.1:8501.

| Page           | Purpose                                                                              |
| -------------- | ------------------------------------------------------------------------------------ |
| Overview       | Dataset statistics, sentiment, topics and classification export                      |
| Campaigns      | Campaign-level sentiment analysis and filtering                                      |
| Product safety | Possible side-effect signals, FDA ingredient report counts and ranked reaction terms |
| Human review   | Searchable review queue with original comments and campaign context                  |

The dashboard reads SQLite without calling Gemini or openFDA.

## 4. Included Results

| Metric                          | Count |
| ------------------------------- | ----: |
| Products                        |     3 |
| Campaigns                       |    10 |
| Posts                           |    86 |
| Unique comments                 | 3,464 |
| Valid classifications           | 3,464 |
| Possible side-effect signals    |   234 |
| Comments requiring human review |   261 |
| Unresolved post references      |    29 |
| FDA report-count snapshots      |     3 |
| FDA reaction snapshots          |     3 |
| Ranked reaction terms           |    30 |

The FDA enrichment snapshots were retrieved on 6 December 2026; the source dataset reported its last update as 28 October 2026. Report-count and reaction caches are independent, with a default lifetime of seven days. Expired results are not displayed as current data. To refresh missing, failed or expired FDA data without classifying comments, run:

```bash
python run_fda.py
```

This requires internet access but no Gemini key. To refresh both FDA datasets regardless of cache age, use `python run_fda.py --force-refresh`.

## 5. Full Processing Mode

To reproduce processing from the original CSV deliveries, copy `.env.example` to `.env`.

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Linux or macOS:

```bash
cp .env.example .env
```

Configure a valid Gemini API key in `.env`. Never commit the actual key.

```dotenv
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-3.1-flash-lite
```

To preserve the demonstration database, use a separate database for reproduction:

```bash
python main.py data/delivery_1 --db reproduction.db
python main.py data/delivery_2 --db reproduction.db
```

The pipeline performs data cleaning, incremental LLM classification, cached FDA report-count and reaction enrichment, and validated CSV export. The alternative database uses `output/reproduction_classified_comments.csv` by default.

Reproduction requires external API access and sufficient API quota. Newly generated model classifications and FDA results may differ from the supplied snapshot. The dashboard uses `campaigns.db` by default.

## 6. Incremental Processing

Process another delivery using:

```bash
python main.py data/delivery_2
```

Existing valid classifications are reused when comment texts have not changed. New and edited comments are processed automatically. Unchanged deliveries with fresh FDA cache entries require no additional external API requests.

## 7. Verification

Verify the supplied production results:

```bash
python inspect_results.py
python inspect_export.py
python verify_dashboard.py
```

Inspect report-count enrichment and test reaction enrichment with mocked responses:

```bash
python inspect_fda.py
python verify_fda_reactions.py
```

Evaluate the stored classifications against the supplied labelled sample:

```bash
python evaluate.py
```

The project passed 124 numbered scenarios across eleven verification scripts during development: the original 110-scenario regression run and 14 additional reaction tests. The final combined regression rerun is pending. See `README.md` for the full suite. Production inspection assertions describe the supplied snapshot; newly classified deliveries may produce different results.

## 8. Deliverables

- `README.md` — Architecture, setup, implementation and limitations.
- `AI_LOG.md` — AI assistance, mistakes, corrections and development decisions.
- `campaigns.db` — Processed demonstration database.
- `output/classified_comments.csv` — Required classification deliverable.
- Python source files, SQL schema, classification prompts and verification scripts.

Final Git inclusion of the demonstration database and CSV must be checked before submission.

## Important Interpretation Note

Possible side-effect classifications are AI-generated screening signals that require human assessment.

openFDA counts describe reports mentioning an ingredient and their reported reaction terms, not confirmed effects caused by the fictional products. Terms can include off-label use and lack of effectiveness. Reports may contain multiple drugs and reactions. These counts do not establish medical causality, product-specific adverse-reaction incidence or comparative product safety.
