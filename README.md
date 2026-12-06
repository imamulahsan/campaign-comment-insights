# Campaign Comment Insights

A reusable data-processing pipeline for analysing social media campaign comments for the fictional pharmaceutical company Halvoria Pharma.

Developed as part of the WEFRA LIFE Junior Software Developer case study.

## Project objective

The application aims to transform messy campaign exports into a structured database, analyse comments using an LLM and provide insights through a web dashboard.

The main priority is identifying comments that may describe possible side effects so they can be reviewed by human experts.

## Technology stack

- Python 3.11
- SQLite
- Flask (planned)
- HTML and CSS (planned)
- LLM integration (planned)
- openFDA API (planned)
- Git for version control

## Current implementation

- Relational SQLite database
- Reusable CSV import pipeline
- Data cleaning and normalization
- Duplicate prevention
- Comment version tracking
- Preservation of comments with missing post references
- Automated import verification

LLM classification, openFDA enrichment, the dashboard and CSV export will be implemented in later milestones.

## Project structure

```text
campaign-comment-insights/
├── data/
│   ├── delivery_1/
│   │   ├── products.csv
│   │   ├── campaigns.csv
│   │   ├── posts.csv
│   │   └── comments.csv
│   ├── delivery_2/
│   │   ├── campaigns.csv
│   │   ├── posts.csv
│   │   └── comments.csv
│   └── labelled_sample.csv
├── output/
├── .gitignore
├── schema.sql
├── main.py
├── importer.py
├── verify_import.py
├── README.md
└── AI_LOG.md
```

## Setup and usage

Python 3.11 is recommended.

The current import pipeline uses only Python's standard library. No additional packages or database server are required.

Import the first delivery:

```bash
python main.py data/delivery_1
```

Import the second delivery:

```bash
python main.py data/delivery_2
```

The SQLite database `campaigns.db` is created automatically.

Future deliveries can be processed using the same command with a different folder path.

```bash
python main.py data/delivery_3
```

Run the automated verification tests:

```bash
python verify_import.py
```

The tests use an in-memory database and do not modify the application's permanent database.

## Database design

```mermaid
erDiagram
    PRODUCTS ||--o{ CAMPAIGNS : has
    CAMPAIGNS ||--o{ POSTS : contains
    POSTS o|--o{ COMMENTS : receives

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
```

The original IDs supplied in the CSV files are used as primary keys.

Foreign-key enforcement is explicitly enabled on the SQLite connection.

Records are imported in dependency order: products, campaigns, posts and comments.

## Data-cleaning decisions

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

### Cleaning assumptions

The correction from P1 to P01 is supported by the campaign name "Exam Season Sleep" and the fact that P01 is the sleep-aid product Calmeryn Night. This correction has not been confirmed by the client.

The campaign budget value 25.000 is interpreted as 25,000 EUR based on German number formatting and the surrounding campaign budgets.

Slash-separated timestamps are interpreted as month/day/year based on unambiguous values in the source data.

Timestamps without explicit timezone information are treated as UTC for consistent comparison. The source timezone is not specified in the brief.

Unrecognized timestamp formats raise an error instead of being silently converted.

## Comments referencing nonexistent posts

Comments must not be discarded simply because their referenced posts are missing.

This is especially important because an unresolved comment could contain a possible side-effect report.

The comments table therefore contains two fields:

- `original_post_id`: preserves the original reference supplied in the CSV.
- `post_id`: stores a valid foreign key or NULL when the referenced post does not exist.

This maintains database integrity while preserving the original comment and its traceability.

The importer also attempts to restore unresolved relationships when missing posts become available in a later delivery.

Unresolved comments will remain available for LLM classification and human review.

## Incremental imports and version tracking

The pipeline uses SQLite upserts to prevent duplicate database records.

For comments, the effective version timestamp is calculated using `edited_at` when available, otherwise `created_at`.

Incoming comments are compared with existing database records:

- New IDs are inserted.
- Newer edited comments replace older versions.
- Comments with unchanged text retain their identity.
- Older comment versions are skipped.

Conflicting texts with identical version timestamps raise an error rather than arbitrarily selecting one version.

This design will support incremental LLM classification, allowing classifications to be reused when comment text has not changed.

## Verification results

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

## Current limitations and future improvements

- Implement LLM classification with reusable results for unchanged comments.
- Integrate openFDA reaction data.
- Build a Flask dashboard and human-review workflow.
- Export classified comments to CSV.
- Evaluate classification quality using the labelled sample.
- Add synthetic tests for transaction rollback and missing-post relationship repair.
- Improve logging and validation for unexpected future data formats.
- Introduce historical version tracking for parent records if future exports provide suitable timestamps.

Currently, historical version protection applies to comments. Products, campaigns and posts do not contain edit timestamps.

## AI assistance

AI assistance was used during development. Details, corrections and verification are documented in `AI_LOG.md`.

## LLM Classification

The application uses Google Gemini 3.1 Flash-Lite to classify German and English campaign comments into six predefined topics, three sentiment categories, and a boolean side-effect flag.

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

Install the dependencies:

```bash
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` and configure a valid Gemini API key.

For a new database, process the deliveries in order:

```bash
python main.py data/delivery_1
python main.py data/delivery_2
```

For development and testing:

```bash
python main.py data/delivery_1 --import-only
python main.py data/delivery_2 --limit 20
python main.py data/delivery_2 --batch-size 10 --request-interval 5
```

API credentials and generated SQLite databases are excluded from Git.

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

All 48 automated test scenarios passed.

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
- Ensure reporting excludes incomplete and outdated classifications.

LLM-generated side-effect flags are potential safety signals for human review, not medically confirmed adverse reactions.
