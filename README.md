# Campaign Comment Insights

A Python application for analysing social media campaign comments for the fictional pharmaceutical company **Halvoria Pharma**. Developed for the WEFRA LIFE Junior Software Developer case study.

The application cleans and imports successive CSV deliveries into SQLite, classifies German and English comments using Google Gemini, enriches products with openFDA ingredient-matching report counts and ranked reaction terms, exports validated classifications and presents the results in an interactive dashboard.

**Safety priority:** possible adverse reactions are conservatively flagged for human assessment. Neither AI-generated flags nor FDA report counts establish medical causality.

## Project status

| Milestone | Scope                           | Status                               | Numbered test scenarios passed |
| --------- | ------------------------------- | ------------------------------------ | -----------------------------: |
| 1         | Data ingestion and SQLite       | Implemented and verified             |                              6 |
| 2         | Incremental LLM classification  | Implemented and verified             |                             42 |
| 3         | openFDA enrichment              | Implemented and verified             |                             45 |
| 4         | Validated CSV export            | Implemented and verified             |                             13 |
| 5         | Interactive dashboard           | Implemented; data-layer tests passed |                             18 |
| 6         | Final submission preparation    | In progress                          |                              — |
| **Total** | **Eleven verification scripts** |                                      |                        **124** |

## Dashboard Preview

The application provides four interactive dashboard pages.
The screenshots below show the application running with
the supplied processed dataset.

### Overview

![Campaign overview](screenshots/01_overview.png)

### Campaign Sentiment Analysis

![Campaign sentiment analysis](screenshots/02_campaigns.png)

### Product Safety and openFDA Enrichment

![Product safety](screenshots/03_product_safety.png)

### Human Review

![Human review interface](screenshots/04_human_review.png)

For installation and demonstration instructions,
see [QUICKSTART.md](QUICKSTART.md).

## Quick start

### Requirements

- Python 3.11 (development environment: 3.11.3), pip and Git.
- Dependencies pinned in `requirements.txt`.
- A valid Gemini API key and internet access for new LLM classifications; internet access for fresh openFDA requests.
- No separate database server is required.

### 1. Install dependencies

From the repository root, in Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
```

On macOS/Linux, activate the environment using `source .venv/bin/activate` instead.

### 2. Configure credentials

```powershell
Copy-Item .env.example .env
```

On macOS/Linux use `cp .env.example .env`. Set the following values in the local `.env` file:

```dotenv
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-3.1-flash-lite
```

Never commit the actual API key. The configured model must be available to the supplied Gemini account.

### 3. Process both deliveries

For a new database, run the supplied deliveries in order:

```bash
python main.py data/delivery_1
python main.py data/delivery_2
```

Each command imports the delivery, classifies pending comments, refreshes missing or expired FDA enrichment and exports the complete classification CSV when all classifications are valid. The SQLite database is created automatically. Delivery 2 relies on the products from Delivery 1.

To process a subsequent delivery, pass its folder to `main.py`. Replaying an unchanged delivery reuses current classifications and fresh FDA records. If processing is interrupted, rerun the same command; completed results are persisted.

### 4. Open the dashboard

```bash
python -m streamlit run dashboard.py
```

Open <http://127.0.0.1:8501>. The dashboard reads `campaigns.db` without modifying it or calling external APIs. With the prepared demonstration database in the repository root, no Gemini key is needed merely to view stored results. FDA counts and reaction charts may be unavailable if their respective caches have expired. See QUICKSTART.md for demo and reproduction instructions.

### 5. Locate the required output

The complete five-column deliverable is `output/classified_comments.csv`. Generate it independently with `python run_export.py` and verify it with `python inspect_export.py`.

The submission is intended to include the processed `campaigns.db` and `output/classified_comments.csv` so reviewers can inspect results without credentials. Final Git inclusion and remote access must be verified before sending the repository link.

## Technology stack

| Technology                   | Purpose                               |
| ---------------------------- | ------------------------------------- |
| Python 3.11                  | Data processing and application logic |
| SQLite                       | Local relational database             |
| Google Gemini / google-genai | Structured LLM classification         |
| requests / openFDA           | External ingredient report enrichment |
| python-dotenv                | Local configuration                   |
| Streamlit 1.68.0             | Interactive dashboard                 |
| Pandas 3.1.2                 | Data preparation and aggregation      |
| Plotly 7.2.0                 | Interactive charts                    |
| CSS                          | Dashboard styling                     |
| Git                          | Version control                       |

## Project structure

```text
campaign-comment-insights/
├── data/
│   ├── delivery_1/             # products, campaigns, posts, comments CSVs
│   ├── delivery_2/             # campaigns, posts, comments CSVs
│   └── labelled_sample.csv
├── assets/
│   └── dashboard.css
├── .streamlit/
│   └── config.toml
├── output/
│   └── classified_comments.csv    # generated
├── campaigns.db               # generated SQLite database
├── .env.example
├── .gitignore
├── requirements.txt
├── schema.sql
├── main.py
├── importer.py
├── classifier.py
├── prompt.txt
├── batch_instructions.txt
├── fda_client.py
├── fda_reactions.py
├── exporter.py
├── dashboard.py
├── dashboard_data.py
├── run_fda.py
├── run_export.py
├── test_fda_api.py            # exploratory live API test
├── test_fda_reactions.py      # exploratory live reaction query
├── inspect_results.py
├── inspect_fda.py
├── inspect_export.py
├── evaluate.py
├── verify_import.py
├── verify_classification.py
├── verify_pipeline.py
├── verify_batch.py
├── verify_batch_pipeline.py
├── verify_fda_schema.py
├── verify_fda_client.py
├── verify_fda_persistence.py
├── verify_fda_reactions.py
├── verify_export.py
├── verify_dashboard.py
├── screenshots/              # dashboard previews
├── QUICKSTART.md
├── README.md
└── AI_LOG.md
```

The tree describes the implemented project, including generated files; it is not a verified list of Git-tracked files.

## Application architecture

```mermaid
flowchart TD
    A[CSV deliveries] --> B[main.py]
    B --> C[importer.py]
    B --> D[classifier.py]
    B --> E[fda_client.py]
    B --> R[fda_reactions.py]
    B --> F[exporter.py]
    C --> G[(SQLite)]
    D <--> G
    D <--> H[Gemini API]
    E <--> G
    E <--> I[openFDA API]
    R <--> G
    R <--> I
    G --> F
    F --> J[classified_comments.csv]
    G --> K[dashboard_data.py]
    K --> L[dashboard.py / Streamlit]
```

The pipeline runs four phases sequentially. The dashboard is launched separately and reads stored results. Standalone FDA and CSV utilities allow individual phases to be run independently.

## Milestone 1 — Data ingestion and SQLite

### Database design

```mermaid
erDiagram
    PRODUCTS ||--o{ CAMPAIGNS : has
    CAMPAIGNS ||--o{ POSTS : contains
    POSTS o|--o{ COMMENTS : receives
    COMMENTS ||--o| CLASSIFICATIONS : has
    PRODUCTS ||--o| FDA_ENRICHMENT : has
    PRODUCTS ||--o| FDA_REACTION_ENRICHMENT : has
    FDA_REACTION_ENRICHMENT ||--o{ FDA_REACTIONS : contains

    PRODUCTS {
        TEXT product_id PK
        TEXT product_name
        TEXT category
        TEXT form
        TEXT active_ingredient
        TEXT launch_date
    }

    CAMPAIGNS {
        TEXT campaign_id PK
        TEXT product_id FK
        TEXT campaign_name
        TEXT start_date
        TEXT end_date
        REAL budget_eur
        TEXT target_age
    }

    POSTS {
        TEXT post_id PK
        TEXT campaign_id FK
        TEXT platform
        TEXT published_at
        INTEGER impressions
        INTEGER likes
    }

    COMMENTS {
        TEXT comment_id PK
        TEXT post_id FK
        TEXT original_post_id
        TEXT author_handle
        TEXT created_at
        TEXT edited_at
        TEXT comment_text
        INTEGER likes
        TEXT version_at
    }
    CLASSIFICATIONS {
        TEXT comment_id PK, FK
        TEXT text_hash
        TEXT topic
        TEXT sentiment
        INTEGER side_effect_flag
        TEXT reason
        TEXT status
        TEXT error_message
        INTEGER needs_review
        TEXT model
        TEXT prompt_version
        TEXT classified_at
    }
    FDA_ENRICHMENT {
        TEXT product_id PK, FK
        TEXT active_ingredient
        TEXT normalized_ingredient
        INTEGER report_count
        TEXT search_query
        TEXT source_last_updated
        TEXT fetched_at
        TEXT status
        TEXT error_message
    }
    FDA_REACTION_ENRICHMENT {
        TEXT product_id PK, FK
        TEXT active_ingredient
        TEXT normalized_ingredient
        TEXT search_query
        TEXT count_field
        INTEGER reaction_limit
        TEXT source_last_updated
        TEXT fetched_at
        TEXT status
        TEXT error_message
    }
    FDA_REACTIONS {
        TEXT product_id PK, FK
        TEXT reaction_term PK
        INTEGER reaction_count
        INTEGER reaction_rank
    }
```

The original IDs supplied in the CSV files are used as primary keys.

Foreign-key enforcement is explicitly enabled on the SQLite connection.

Records are imported in dependency order: products, campaigns, posts and comments.

### Data-cleaning decisions

| Problem                            | Example                          | Solution                                     |
| ---------------------------------- | -------------------------------- | -------------------------------------------- |
| Duplicate campaign IDs             | C05                              | Primary key and upsert                       |
| Duplicate post IDs                 | PO0011                           | Primary key and upsert                       |
| Duplicate comment IDs              | 75 excess rows in Delivery 1     | Deduplicate by ID and version timestamp      |
| Incorrect product reference        | C07 references P1                | Correct to P01                               |
| Inconsistent campaign dates        | 01.12.2025                       | Convert to ISO date format                   |
| Inconsistent timestamps            | German, US, ISO and Unix formats | Normalize to YYYY-MM-DD HH:MM:SS             |
| German number formatting           | 25.000, 86.073                   | Interpret observed thousands separators      |
| Platform abbreviations             | FB, IG, Insta                    | Normalize platform names                     |
| Inconsistent capitalization        | facebook, youtube                | Standardize platform names                   |
| Missing impressions                | PO0023, PO0058                   | Store NULL rather than zero                  |
| Blank comment text                 | 18 records in Delivery 1         | Preserve original records                    |
| Character encoding                 | German characters and emojis     | Explicit UTF-8 decoding                      |
| Missing products.csv in Delivery 2 | Later delivery                   | Reuse existing product records               |
| Missing post references            | 29 after both deliveries         | Preserve comments with nullable foreign keys |

The original CSV files are kept unchanged. Cleaning is performed during import.

#### Cleaning assumptions

The correction from P1 to P01 is supported by the campaign name "Exam Season Sleep" and the fact that P01 is the sleep-aid product Calmeryn Night. This correction has not been confirmed by the client.

The campaign budget value 25.000 is interpreted as 25,000 EUR based on German number formatting and the surrounding campaign budgets.

Slash-separated timestamps are interpreted as month/day/year based on unambiguous values in the source data.

Timestamps without explicit timezone information are treated as UTC for consistent comparison. The source timezone is not specified in the brief.

Unrecognized timestamp formats raise an error instead of being silently converted.

### Comments referencing nonexistent posts

Comments must not be discarded simply because their referenced posts are missing.

This is especially important because an unresolved comment could contain a possible side-effect report.

The comments table therefore contains two fields:

- `original_post_id`: preserves the original reference supplied in the CSV.
- `post_id`: stores a valid foreign key or NULL when the referenced post does not exist.

This maintains database integrity while preserving the original comment and its traceability.

The importer also attempts to restore unresolved relationships when missing posts become available in a later delivery.

Unresolved comments remain available for LLM classification and human review.

### Incremental imports and version tracking

The pipeline uses SQLite upserts to prevent duplicate database records.

For comments, the effective version timestamp is calculated using `edited_at` when available, otherwise `created_at`.

Incoming comments are compared with existing database records:

- New IDs are inserted.
- Newer edited comments replace older versions.
- Comments with unchanged text retain their identity.
- Older comment versions are skipped.

Conflicting texts with identical version timestamps raise an error rather than arbitrarily selecting one version.

This design supports incremental LLM classification, allowing classifications to be reused when comment text has not changed.

### Verification results

| Test                                       | Result |
| ------------------------------------------ | -----: |
| Unique comments after Delivery 1           |   3030 |
| Unique comments after Delivery 2           |   3464 |
| Unique comments after replaying Delivery 2 |   3464 |
| Unique comments after replaying Delivery 1 |   3464 |
| New comment IDs in Delivery 2              |    434 |
| Changed comment texts                      |     30 |
| Existing incoming IDs with unchanged text  |     39 |
| Older comment versions skipped             |     30 |
| Unresolved post references                 |     29 |
| Foreign-key violations                     |      0 |

All automated import verification tests passed.

Complete comment snapshots were compared after replaying both deliveries to verify that existing records and edited texts remained unchanged.

Historical version protection applies to comments. Products, campaigns and posts do not contain edit timestamps. Future improvements include stricter validation of unexpected input formats, more transaction rollback tests and parent-record versioning when suitable timestamps become available. Missing-post relationship repair is already covered by the classification pipeline tests.

## Milestone 2 — LLM classification

The application is configured to use Google Gemini 3.1 Flash-Lite to classify German and English campaign comments into six predefined topics, three sentiment categories, and a boolean side-effect flag.

Classification instructions are maintained separately in `prompt.txt` and `batch_instructions.txt`.

### Classification design

- Structured JSON responses enforce the expected output format.
- Python validation checks allowed labels, required fields and boolean values.
- Possible adverse reactions take priority over other topics.
- Blank comments are classified locally without API requests.
- SHA-256 fingerprints detect edited comments and enable reuse of existing classifications.
- Failed classifications remain eligible for retry.
- Comments with possible side effects, unresolved post references or outdated classifications require human review.

### Batch processing and API efficiency

The application processes up to ten nonblank comments per API request. Each batch response is validated against the original comment IDs to detect missing, duplicate or unexpected results.

Requests are paced using a minimum five-second interval between request starts.

The production classification run processed 3,464 unique comments:

| Metric                                 | Result |
| -------------------------------------- | -----: |
| Successful LLM classifications         |  3,444 |
| Locally processed blank comments       |     20 |
| Application-level API request attempts |    346 |
| Remaining failed classifications       |      0 |
| Pending classifications                |      0 |

Compared with one request per nonblank comment, batching reduced the number of application-level API requests by approximately 89.95%.

During the production run, a server error interrupted batch processing. Previously completed classifications were preserved, and restarting the pipeline successfully processed the remaining comments.

Replaying the same delivery after completion required zero additional API requests.

### Running the classification pipeline

Follow the Quick start instructions to configure credentials and process both deliveries. For development and testing:

```bash
python main.py data/delivery_1 --import-only
python main.py data/delivery_2 --limit 20
python main.py data/delivery_2 --batch-size 10 --request-interval 5
```

API credentials and local test/backup databases must remain excluded from Git. Only the intended demonstration database is to be included in the submission.

### Classification results

The completed dataset contains:

| Topic              | Comments |
| ------------------ | -------: |
| effect             |    1,389 |
| other              |      659 |
| usage_question     |      471 |
| price_availability |      438 |
| spam               |      273 |
| side_effect        |      234 |

Sentiment distribution:

| Sentiment | Comments |
| --------- | -------: |
| positive  |    1,366 |
| neutral   |    1,269 |
| negative  |      829 |

A total of 261 unique comments require human review, including 234 possible side-effect comments and 29 unresolved post references. Two comments belong to both groups.

### Classification evaluation

The supplied `labelled_sample.csv` contains 20 reference classifications.

Only comments whose reference text exactly matches the current stored text are evaluated. Two samples, CM002180 and CM001235, were excluded because their text differs from the current database version.

Results for the 18 comparable samples:

| Metric                    |       Result |
| ------------------------- | -----------: |
| Topic accuracy            | 100% (18/18) |
| Sentiment accuracy        | 100% (18/18) |
| Side-effect flag accuracy | 100% (18/18) |
| Exact match accuracy      | 100% (18/18) |
| Side-effect precision     |         100% |
| Side-effect recall        |         100% |
| Side-effect F1 score      |         100% |
| True positives            |            3 |
| True negatives            |           15 |
| False positives           |            0 |
| False negatives           |            0 |

These results are encouraging but are based on a small reference sample and do not establish perfect classification accuracy across the full dataset.

Manual inspection identified potential false-positive side-effect classifications when existing symptoms returned after temporary relief. The conservative classification policy prioritizes avoiding missed adverse reactions over minimizing false alarms.

### Automated verification

The following scripts verify data ingestion, classification validation, incremental processing, batch processing and failure recovery:

```bash
python verify_import.py
python verify_classification.py
python verify_pipeline.py
python verify_batch.py
python verify_batch_pipeline.py
```

All 42 classification-related scenarios passed (48 cumulative, including six import scenarios).

The completed production database can be inspected and evaluated without additional API requests:

```bash
python inspect_results.py
python evaluate.py
```

### Limitations and future improvements

- Implement bounded automatic retries with exponential backoff for temporary API failures.
- Improve API error diagnostics and quota monitoring.
- Evaluate classification performance using a larger and more representative labelled dataset.
- Investigate false-positive flags involving returning existing symptoms.
- Support deliberate reclassification when the model or classification prompt changes.
- Expand validation and monitoring of semantic classification errors. Current reporting already excludes incomplete and outdated classifications from classification analytics.

LLM-generated side-effect flags are potential safety signals for human review, not medically confirmed adverse reactions.

## Milestone 3 — openFDA enrichment

The application enriches pharmaceutical products with adverse-event report counts and the ten most-reported reaction terms per active ingredient, retrieved from the public openFDA drug event API.

Endpoint:

`https://api.fda.gov/drug/event.json`

The fictional product names are not used directly in API searches. Instead, the application searches for their real active ingredients.

### Ingredient normalization

An explicit mapping converts stored pharmaceutical ingredient descriptions into exact FDA search terms.

| Product        | Original active ingredient | FDA search term               |
| -------------- | -------------------------- | ----------------------------- |
| Calmeryn Night | Diphenhydramine HCl 50 mg  | DIPHENHYDRAMINE HYDROCHLORIDE |
| Gastrelle      | Calcium Carbonate 680mg    | CALCIUM CARBONATE             |
| Dermolyx       | hydrocortisone 1%          | HYDROCORTISONE                |

Original ingredient descriptions are preserved in the database. Unsupported ingredients are rejected rather than guessed.

### API search strategy

The application searches the harmonized ingredient field:

`patient.drug.openfda.substance_name.exact`

Example query:

`patient.drug.openfda.substance_name.exact:"CALCIUM CARBONATE"`

The request uses `limit=1` to avoid downloading unnecessary report records. The total matching report count is extracted from:

`response["meta"]["results"]["total"]`

A second query uses the same ingredient search with these additional parameters:

```python
params = {
    "search": search_query,
    "count": "patient.reaction.reactionmeddrapt.exact",
    "limit": 10
}
```

The `results` array contains reaction `term` and `count` values. The application validates the response, rejects duplicate terms and invalid counts, and ranks terms by descending count, with alphabetical tie-breaking. Ten terms were selected because the assignment does not specify a ranking length. Terms are preserved even when they describe off-label use or lack of effectiveness rather than physiological symptoms.

No API key is required for the implemented workload.

### Database persistence

The `fda_enrichment` table maintains one current enrichment record per product.

It stores:

- Product ID and original active ingredient.
- Normalized ingredient and exact API search query.
- Matching report count.
- FDA dataset update date.
- Retrieval timestamp in UTC.
- Processing status and error details.

The product ID is both a primary key and a foreign key referencing the products table.

SQLite UPSERT operations update existing enrichment records without creating duplicates.

The additional `fda_reaction_enrichment` table stores a separate current snapshot per product, including original and normalized ingredient, search query, count field, reaction limit, source update date, retrieval time, status and error details. Its child table `fda_reactions` stores reaction terms, counts and ranks. A composite primary key prevents duplicate terms per product, and a unique constraint prevents duplicate rank positions. Snapshot metadata and child rows are replaced atomically in one transaction.

### Caching and incremental enrichment

The default cache lifetime is seven days. Total report counts and reaction snapshots have independent caches. Reaction cache reuse additionally checks the count field, requested limit and stored rank sequence.

Existing enrichment results are reused when:

- The original active ingredient remains unchanged.
- The normalized ingredient remains unchanged.
- The search query remains unchanged.
- The stored status is successful or confirmed no-results.
- The retrieval timestamp is valid and the cache has not expired.

Failed, expired, missing or outdated records are eligible for another retrieval attempt.

A forced refresh can bypass the cache.

### Error handling

Three enrichment statuses are supported:

| Status     | Meaning                                      | Report count    |
| ---------- | -------------------------------------------- | --------------- |
| success    | Valid FDA response                           | Retrieved count |
| no_results | Confirmed HTTP 404 no-matches response       | 0               |
| failed     | Network, HTTP or response-validation failure | NULL            |

Timeouts, invalid responses, unsupported ingredients and HTTP errors are handled explicitly.

A failed request is never interpreted as zero adverse-event reports.

Products are processed independently, allowing successful results to be preserved when another product fails.

### Production enrichment results

The following counts were retrieved on 6 December 2026. The FDA dataset reported its last update as 28 October 2026.

| Product         | Campaign side-effect signals | FDA ingredient-matching reports |
| --------------- | ---------------------------: | ------------------------------: |
| Calmeryn Night  |                           53 |                         401,297 |
| Gastrelle       |                           87 |                         359,787 |
| Dermolyx        |                           92 |                         114,667 |
| Unknown product |                            2 |                  Not applicable |

These values are a recorded snapshot. The application retrieves and stores counts dynamically rather than hardcoding them.

The initial report-count enrichment required three API requests. The subsequent reaction enrichment required another three API requests and stored 30 reaction rows across three snapshots. Immediate replay reused all six cached results and required zero additional requests. Exploratory requests are not included in these production enrichment counts.

Example top three reaction terms from the retrieved snapshot:

| Product        | Rank 1                 | Rank 2                    | Rank 3                    |
| -------------- | ---------------------- | ------------------------- | ------------------------- |
| Calmeryn Night | OFF LABEL USE (33,774) | FATIGUE (32,719)          | DRUG INEFFECTIVE (29,687) |
| Gastrelle      | FATIGUE (32,124)       | DRUG INEFFECTIVE (31,953) | PAIN (28,764)             |
| Dermolyx       | OFF LABEL USE (13,803) | DRUG INEFFECTIVE (13,277) | FATIGUE (11,965)          |

All ten terms per ingredient are stored and available in the Product safety page when the reaction cache is valid.

### Running FDA enrichment

FDA enrichment is automatically included in the delivery pipeline:

```bash
python main.py data/delivery_2
```

Skip FDA enrichment:

```bash
python main.py data/delivery_2 --skip-fda
```

Force FDA refresh:

```bash
python main.py data/delivery_2 --refresh-fda
```

Configure cache lifetime for this pipeline run (the dashboard uses the default seven-day policy):

```bash
python main.py data/delivery_2 --fda-max-age-days 14
```

Refresh FDA data independently of comment processing:

```bash
python run_fda.py
```

Force an independent refresh:

```bash
python run_fda.py --force-refresh
```

Both the pipeline and standalone utility refresh report counts and reaction rankings. A recorded failure in either module contributes to the nonzero exit status.

Inspect persisted FDA report counts (this existing inspection script checks report-count snapshots):

```bash
python inspect_fda.py
```

The `--import-only` option skips Gemini classification, FDA enrichment and CSV export.

### Verification

Automated FDA verification scripts:

```bash
python verify_fda_schema.py
python verify_fda_client.py
python verify_fda_persistence.py
```

All 31 original FDA-related automated test scenarios passed again after the extension. The additional `python verify_fda_reactions.py` passed 14 scenarios covering retrieval, ranking, caching, response validation, persistence, transaction rollback and failure handling (45 FDA scenarios in total).

The original 79 cumulative scenarios through Milestone 3 were supplemented by 14 reaction scenarios during final preparation.

Production integration checks confirmed:

- Three valid FDA report-count records and three reaction snapshots containing 30 ranked terms.
- All 3,464 comments and classifications preserved.
- Zero pending classifications.
- Zero foreign-key violations.
- Successful SQLite integrity checks.
- Zero Gemini and openFDA requests when replaying an unchanged delivery with fresh cached results.

### Interpretation and limitations

FDA report counts represent records matching an active ingredient, not confirmed adverse reactions caused by the fictional campaign products. Reaction counts are reported terms within matching records; one record may contain multiple drugs and multiple reactions. Terms such as OFF LABEL USE and DRUG INEFFECTIVE are not necessarily physiological side effects. Counts are not incidence rates and must not be summed to infer a unique report total.

The searches are not restricted by country, reporting period, dosage, administration route or drug involvement role. Reports may contain multiple medications, and harmonized ingredient fields may be incomplete.

Exact ingredient matching may exclude related chemical variants. Diphenhydramine and diphenhydramine hydrochloride are indexed separately; this implementation searches the hydrochloride salt to match the supplied formulation.

Campaign comment signals and FDA report counts describe different populations and reporting systems. They must not be interpreted as directly comparable adverse-reaction rates or used to establish comparative product safety.

Current implementation limitations include:

- Ingredient normalization supports the supplied formulations only.
- Only the latest enrichment snapshot is retained.
- A failed refresh replaces the previous snapshot with an explicit unavailable status.
- Automatic retry backoff is not implemented.
- Cache freshness reflects retrieval time, not necessarily freshness of the underlying FDA dataset.

Data source: https://open.fda.gov/apis/drug/event/

## Milestone 4 — CSV classification export

The application generates a complete CSV containing the current classification of every unique comment.

The default output location is:

`output/classified_comments.csv`

### Output format

The CSV contains exactly the five required columns:

| Column           | Description                            |
| ---------------- | -------------------------------------- |
| comment_id       | Unique comment identifier              |
| topic            | Assigned classification topic          |
| sentiment        | Positive, neutral or negative          |
| side_effect_flag | Lowercase boolean value: true or false |
| reason           | Short classification explanation       |

The file uses UTF-8 encoding and deterministic ordering by comment ID.

Python's built-in CSV library handles commas, quotation marks and special characters correctly.

### Export validation

Before generating the CSV, the exporter verifies that:

- Every comment has a completed classification.
- Stored classification fingerprints match the current comment text.
- Topic and sentiment values are valid.
- Side-effect flags contain valid boolean values.
- Side-effect topics and flags are consistent.
- Classification reasons are present.
- No comments are silently excluded.

Blank comments and comments with unresolved post references are included when their classifications are valid.

Missing, failed, outdated or invalid classifications prevent a complete final export.

### Safe file generation

The exporter writes the complete CSV into a temporary file before replacing the destination file.

If validation or file writing fails before replacement, the previous CSV is preserved.

An existing CSV may represent an older database snapshot when processing fails or export is skipped. The pipeline prints an explicit warning in these situations.

### Production export results

| Metric                                               |        Result |
| ---------------------------------------------------- | ------------: |
| Exported comments                                    |         3,464 |
| Unique comment IDs                                   |         3,464 |
| Required columns                                     |             5 |
| True side-effect flags                               |           234 |
| False side-effect flags                              |         3,230 |
| File size                                            | 300,341 bytes |
| External API requests required for standalone export |             0 |

Every exported row was verified against the current SQLite database.

Repeated exports of the unchanged dataset produced identical SHA-256 hashes, confirming deterministic CSV content.

### Running the exporter

Generate the CSV independently:

```bash
python run_export.py
```

Specify a custom output location:

```bash
python run_export.py --output output/custom_classified_comments.csv
```

Verify the production CSV:

```bash
python inspect_export.py
```

### Complete delivery pipeline

CSV generation is automatically included in the main delivery pipeline:

```bash
python main.py data/delivery_2
```

For a new database, import and process both deliveries in order:

```bash
python main.py data/delivery_1
python main.py data/delivery_2
```

The pipeline performs four phases:

1. Data ingestion and cleaning.
2. Incremental LLM classification.
3. Cached openFDA enrichment.
4. Validated CSV export.

Optional execution modes:

```bash
python main.py data/delivery_2 --skip-export
python main.py data/delivery_2 --skip-fda
python main.py data/delivery_2 --import-only
python main.py data/delivery_2 --output output/custom.csv
```

The import-only option skips classification, FDA enrichment and CSV export.

A failed FDA request does not prevent exporting complete and valid comment classifications because the required CSV does not depend on FDA data. The pipeline still reports the FDA failure through its exit code.

Incomplete classifications prevent final CSV generation.

Alternative database paths use separate default CSV filenames to reduce the risk of overwriting production output.

### Automated verification

Run the export tests:

```bash
python verify_export.py
```

All 13 automated export test scenarios passed, covering:

- Complete classification retrieval.
- Exact CSV column names.
- Unique IDs and deterministic ordering.
- Boolean formatting.
- UTF-8 encoding and CSV escaping.
- Missing and failed classifications.
- Outdated classification fingerprints.
- Inconsistent side-effect values.
- Safe replacement of existing CSV files.
- Preservation of existing files after validation failure.
- Empty database handling.
- Database integrity.

Before the reaction extension, the project passed 92 automated test scenarios across data ingestion, classification, FDA enrichment and CSV export.

Production integration tests confirmed that replaying an unchanged delivery with fresh FDA cache entries requires zero Gemini requests and zero openFDA requests while generating an identical classification CSV.

### Limitations

The exporter loads all classification rows into memory, which is appropriate for the supplied dataset but could be replaced with a streaming implementation for significantly larger datasets.

The required `output/classified_comments.csv` must be explicitly included in the final submission; other generated outputs should remain excluded.

The automated tests verify preservation of existing output after validation failures. Operating-system write failures and locked output files have not been independently simulated.

## Milestone 5 — Interactive dashboard

The application includes a Streamlit dashboard designed for campaign analysis, product safety monitoring and human assessment of flagged customer feedback.

### Starting the dashboard

After processing the supplied deliveries, start the application:

```bash
python -m streamlit run dashboard.py
```

Open http://127.0.0.1:8501 in a web browser.

The dashboard is configured to run locally, and Streamlit usage telemetry is disabled.

### Dashboard pages

#### Overview

Provides a consolidated view of the dataset:

- Total comments and classification coverage.
- Overall sentiment distribution.
- Comment topic distribution.
- Possible side-effect signals.
- Comments requiring human review.
- Missing post references and blank comments.
- FDA enrichment freshness.
- Download of current validated classifications.

#### Campaigns

Provides campaign-level sentiment analysis with:

- Product, campaign and platform filters.
- Positive and negative sentiment percentages.
- Stacked sentiment charts.
- Percentage and absolute comment-count display modes.
- Detailed campaign summary tables.

Sentiment percentages are calculated using valid classifications only.

Comments without resolved campaign relationships remain visible under the Unknown category.

#### Product safety

Provides product-level safety monitoring with:

- Counts of comments flagged for possible side effects.
- Flagged-comment percentages.
- FDA ingredient-matching report counts.
- Ranked charts of up to ten reported reaction terms per ingredient alongside campaign signals.
- Independent reaction-cache validation and retrieval metadata.
- Product filtering.
- FDA query and retrieval metadata.
- Cache freshness indicators.
- Explicit handling of missing, failed and outdated FDA enrichment.

Campaign safety signals and FDA report counts describe different populations and reporting methodologies. They must not be interpreted as comparable adverse-reaction rates or evidence of causality.

#### Human review

Provides a searchable review queue containing:

- Possible side-effect signals.
- Unresolved post references.
- Missing, failed or outdated classifications.
- Original German and English comment text.
- AI classification explanations.
- Associated product, campaign, post and platform information.
- Filtered review queue CSV download.

Review categories may overlap. Each comment appears only once in the complete review queue.

The interface supports manual assessment but does not currently persist reviewer decisions. Supplementary review exports mitigate spreadsheet formula injection by prefixing potentially dangerous text values; original stored comments are unchanged. This mitigation is not a universal guarantee across spreadsheet applications.

### Dashboard architecture

The dashboard separates data access from presentation:

| File                   | Responsibility                                                    |
| ---------------------- | ----------------------------------------------------------------- |
| dashboard.py           | Streamlit interface, navigation, charts and user interaction      |
| dashboard_data.py      | Read-only database queries, validation, filtering and aggregation |
| assets/dashboard.css   | Dashboard visual styling                                          |
| .streamlit/config.toml | Local server configuration and application theme                  |
| verify_dashboard.py    | Dashboard data validation and regression tests                    |

The dashboard reads a consistent SQLite snapshot and does not directly invoke Gemini or openFDA.

Refreshing the dashboard or changing filters does not consume external API quota.

### Production dashboard statistics

| Metric                          | Result |
| ------------------------------- | -----: |
| Products                        |      3 |
| Campaigns                       |     10 |
| Posts                           |     86 |
| Unique comments                 |  3,464 |
| Valid classifications           |  3,464 |
| Positive sentiment              |  1,366 |
| Neutral sentiment               |  1,269 |
| Negative sentiment              |    829 |
| Possible side effects           |    234 |
| Comments requiring human review |    261 |
| Unresolved post references      |     29 |
| Blank comments                  |     20 |
| FDA report-count snapshots      |      3 |
| FDA reaction snapshots          |      3 |
| Stored reaction terms           |     30 |

The reported counts describe the supplied assignment dataset.

### Testing

Run dashboard verification:

```bash
python verify_dashboard.py
```

All 18 dashboard test scenarios passed.

The project has passed 124 numbered scenarios across eleven verification scripts during development (the original full 110-scenario regression run plus 14 new reaction tests). The original 18 dashboard tests passed again after reaction integration. Direct data loading confirmed three fresh reaction snapshots and 30 rows. The Streamlit server started; final browser verification of the new charts is still to be confirmed.

The dashboard tests verify database counts, classification validity, filtering, campaign aggregation, product safety aggregation, FDA freshness handling, review queue completeness, search functionality and database integrity.

### Limitations and future improvements

- Automated dashboard tests cover data-access and aggregation logic rather than browser interactions.
- The current implementation loads the dataset into memory.
- Reviewer decisions are not persisted.
- Campaign and product filters use display names, which are unique in the supplied dataset.
- Some custom CSS selectors depend on Streamlit's internal component structure.
- FDA enrichment must be refreshed through the processing pipeline or standalone FDA utility.
- AI-generated safety signals require human assessment and are not confirmed medical adverse reactions.

Future improvements could include persistent review workflows, reviewer audit trails, pagination for larger datasets, browser-level automated testing and authentication for multi-user deployment.

## Milestone 6 — Final submission preparation

The core assignment features are implemented. A preliminary credential audit found no tracked `.env` or matching Google API key patterns in the inspected Git history. A separate clean Windows virtual environment successfully installed the pinned dependencies, passed `pip check`, loaded the original demonstration database without a Gemini key and started Streamlit. Those clean-environment checks preceded the reaction extension.

Final assignment review identified two omissions: the CSV filename did not match the brief, and openFDA enrichment initially retrieved totals rather than ranked reaction terms. Both are corrected. The renamed CSV was verified row by row and had an identical SHA-256 hash to the old file. The extended pipeline replay completed with exit code 0, zero Gemini/FDA calls and an unchanged CSV hash. The standalone FDA utility reused six cached snapshots with exit code 0.

Before submission, rerun the eleven verification scripts, confirm the new reaction charts in the browser, refresh the Product safety screenshot, verify the final database and CSV are included, repeat the credential audit, and push the complete Git history to GitHub. Verify reviewer access and email the repository link. Final remote packaging and access are not yet confirmed.

## Complete verification suite

Run the following scripts from the repository root in the configured environment. The first ten scripts in the table use in-memory databases and mocked external calls where applicable; dashboard verification reads the populated local database. No live API requests are needed for this regression suite.

| Script                      | Numbered scenarios passed |
| --------------------------- | ------------------------: |
| `verify_import.py`          |                         6 |
| `verify_classification.py`  |                        12 |
| `verify_pipeline.py`        |                         8 |
| `verify_batch.py`           |                        14 |
| `verify_batch_pipeline.py`  |                         8 |
| `verify_fda_schema.py`      |                         8 |
| `verify_fda_client.py`      |                        13 |
| `verify_fda_persistence.py` |                        10 |
| `verify_fda_reactions.py`   |                        14 |
| `verify_export.py`          |                        13 |
| `verify_dashboard.py`       |                        18 |
| **Total**                   |                   **124** |

PowerShell example (stops on the first failure):

```powershell
$tests = @(
    "verify_import.py", "verify_classification.py", "verify_pipeline.py",
    "verify_batch.py", "verify_batch_pipeline.py", "verify_fda_schema.py",
    "verify_fda_client.py", "verify_fda_persistence.py", "verify_fda_reactions.py", "verify_export.py",
    "verify_dashboard.py"
)
foreach ($test in $tests) {
    python $test
    if ($LASTEXITCODE -ne 0) { throw "Failed: $test" }
}
```

Production inspection and labelled-sample evaluation:

```bash
python inspect_results.py
python inspect_fda.py
python inspect_export.py
python evaluate.py
```

The production inspection scripts and dashboard verification contain assertions specific to the supplied dataset and its recorded classifications. A fresh LLM run can produce different labels and counts; FDA data also changes over time. `inspect_fda.py` expects fresh cache entries. These checks are snapshot verification, not general acceptance criteria for future deliveries. The 124 numbered scenarios do not establish perfect model accuracy, complete browser coverage or exhaustive pipeline failure-path coverage.

## AI assistance

ChatGPT was used as a development assistant for architecture, implementation suggestions, debugging, test design and documentation. Gemini is used by the application for comment classification. Implementation decisions, observed AI mistakes, corrections and verification are documented in [AI_LOG.md](AI_LOG.md).
