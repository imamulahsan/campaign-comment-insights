# Quick Start — Campaign Comment Insights

WEFRA LIFE Junior Software Developer Case Study

## 1. Requirements

- Python 3.11
- Internet connection for dependency installation
- Gemini API key only for new LLM classifications

SQLite is included with Python. No separate database server is required.

## 2. Installation

Open a terminal in the project directory.

Create a virtual environment:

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

Install the dependencies:

```bash
python -m pip install -r requirements.txt
```

## 3. Demo Mode — Recommended for Initial Review

The submission package includes a processed SQLite database named `campaigns.db` and the required classification CSV in `output/classified_comments.csv`.

No Gemini API key is required to inspect the existing results.

Start the dashboard:

```bash
python -m streamlit run dashboard.py
```

Open http://127.0.0.1:8501.

The dashboard contains four pages:

| Page           | Purpose                                                             |
| -------------- | ------------------------------------------------------------------- |
| Overview       | Dataset statistics, sentiment, topics and classification export     |
| Campaigns      | Campaign-level sentiment analysis and filtering                     |
| Product safety | Possible side-effect signals and openFDA ingredient report counts   |
| Human review   | Searchable review queue with original comments and campaign context |

The dashboard reads SQLite without calling Gemini or openFDA.

## 4. Included Results

The processed database contains:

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
| FDA enrichment records          |     3 |

The FDA enrichment snapshot was retrieved on 6 December 2026. The default cache lifetime is seven days. Expired FDA counts are identified as unavailable in the main dashboard metrics, while stored historical retrieval details remain accessible.

## 5. Full Processing Mode

To reproduce processing from the original CSV deliveries, copy `.env.example` to `.env`.

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Configure a valid Gemini API key in `.env`.

```dotenv
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-3.1-flash-lite
```

To preserve the supplied demonstration database, use a separate database for reproduction:

```bash
python main.py data/delivery_1 --db reproduction.db
python main.py data/delivery_2 --db reproduction.db
```

The pipeline performs data cleaning, incremental LLM classification, cached FDA enrichment and validated CSV export.

Reproduction requires external API access and sufficient API quota. Newly generated model classifications and FDA report counts may differ from the supplied snapshot.

The dashboard uses `campaigns.db` by default.

## 6. Incremental Processing

Process another delivery using:

```bash
python main.py data/delivery_2
```

Existing valid classifications are reused when comment texts have not changed. New and edited comments are processed automatically.

Unchanged deliveries with fresh FDA cache entries require no additional external API requests.

## 7. Verification

Verify the supplied production results:

```bash
python inspect_results.py
python inspect_export.py
python verify_dashboard.py
```

Inspect FDA enrichment and cache freshness:

```bash
python inspect_fda.py
```

Evaluate the stored classifications against the supplied labelled sample:

```bash
python evaluate.py
```

The complete regression suite passed 110 numbered test scenarios during development.

Additional verification commands and implementation details are available in `README.md`.

## 8. Deliverables

- `README.md` — Architecture, setup, implementation and limitations.
- `AI_LOG.md` — AI assistance, mistakes, corrections and development decisions.
- `campaigns.db` — Processed demonstration database.
- `output/classified_comments.csv` — Required classification deliverable.
- Python source files, SQL schema, classification prompts and verification scripts.

## Important Interpretation Note

Possible side-effect classifications are AI-generated screening signals that require human assessment.

openFDA ingredient-matching report counts do not establish medical causality, product-specific adverse-reaction incidence or comparative product safety.
