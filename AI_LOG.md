# AI Development Log

## AI tools used

ChatGPT was used as a development assistant throughout the project.

It helped with:

- Breaking the assignment into smaller development milestones.
- Designing the SQLite database schema.
- Understanding Python and SQL concepts.
- Suggesting implementation code.
- Investigating data-quality problems.
- Designing verification tests.
- Preparing project documentation.

I implemented the project locally, executed the commands, inspected the database results and committed the changes incrementally.

## Milestone 1 — Data Ingestion and SQLite

### Corrections and refinements

### AI mistake: Timestamp normalization needed additional formats

The initial timestamp normalization function supported only standard year-month-day timestamps with hours and minutes or seconds.

This was sufficient for the posts in Delivery 1 but not for all comment records.

Inspection of the comment data identified additional timestamp representations, including German dates, US dates, ISO timestamps and Unix timestamps.

The function was extended to support these formats. I verified the conversions individually in PowerShell before importing the comments.

### Data-quality refinement: Campaign budget required special number handling

The initial database design used a REAL column for campaign budgets.

However, inspecting the actual campaigns CSV revealed the value `25.000`.

Direct conversion using Python's float function would produce 25.0 instead of the likely intended value of 25,000 EUR.

A normalization function was introduced to recognize the observed German thousands separator format.

I verified that the function returned 25000.0 and checked the stored C04 campaign record.

This interpretation remains a documented assumption.

### Verification

AI-generated implementation suggestions were checked through local execution, SQL queries and automated tests.

The import pipeline successfully processed both deliveries, including repeated imports and reprocessing the older delivery.

Complete database comment snapshots were compared to verify that replaying deliveries did not revert edited comments.

Six numbered import tests passed. Delivery 1 contained 3,030 unique comments; Delivery 2 added 434 new comments and updated 30 existing comment texts. The final database contains 3,464 unique comments, including 29 with unresolved post references. Replays preserved the latest comment versions.

## Milestone 2 — LLM Classification

### AI mistake: Non-portable dependency file generation

AI suggestion: Generate requirements.txt using PowerShell output redirection:

```powershell
python -m pip freeze > requirements.txt
```

Problem: Git treated the generated requirements file as binary because of its encoding. This reduced portability and prevented normal text-based Git diffs.

Correction: Regenerated the dependency file using explicit UTF-8 encoding:

```powershell
python -m pip freeze | Out-File -Encoding utf8 requirements.txt
```

Verified dependency compatibility with `python -m pip check` and committed the encoding correction.

Lesson learned: AI-generated terminal commands should account for differences between operating systems and shells.

### AI design limitation: Individual API requests exceeded practical quota constraints

Initial AI suggestion: Send one comment per Gemini API request.

Problem: The combined dataset contained 3,444 nonblank comments. The configured API quota allowed only 500 requests per day, making individual requests impractical within the assignment timeframe.

Correction: Implemented batch classification with ten comments per request, structured JSON arrays and strict comment-ID validation. Added request pacing and persistent failure recovery.

The completed production run required 346 application-level request attempts, including one failed batch attempt, representing approximately 89.95% fewer requests than individual classification.

Lesson learned: External service constraints should be checked early when designing an application that depends on an API.

### AI classification limitation: Returning symptoms interpreted as side effects

Observed model output: Gemini classified comments such as CM000015, describing burning returning after approximately 20 minutes, as possible side effects.

Problem: The comment may describe temporary effectiveness rather than a new adverse reaction. Similar potentially unnecessary flags were observed for returning itching.

Response: Manually inspected the classifications and retained the conservative flags for human review because the assignment prioritizes avoiding missed adverse reactions.

A complete prompt revision and reclassification were not performed. The limitation is documented for future improvement.

Lesson learned: Structurally valid LLM responses can still contain semantic classification errors. Human review and representative evaluation remain necessary.

### AI explanation limitation: Unsupported contextual inference

Observed model output: For CM000012, the model described a recommendation based on a television advertisement.

Problem: The original comment stated that the user had seen the product or content on television but did not explicitly identify it as an advertisement.

Response: Identified the unsupported inference during manual review and documented it as a limitation. The original classification was retained.

Lesson learned: LLM-generated explanations should be grounded in the supplied text and should not introduce unnecessary assumptions.

### Verification approach

All AI-assisted implementation changes were tested locally. Automated tests used in-memory SQLite databases and mocked API responses.

Real API smoke tests, full dataset processing, interruption recovery, database integrity checks and labelled-sample evaluation were used to verify application behaviour.

The evaluation achieved complete agreement with the reference labels on 18 comparable samples. Two samples were excluded because their reference text differed from the current stored text. The small evaluation sample does not guarantee equivalent performance on the entire dataset.

The 42 classification-related numbered test scenarios passed, bringing the cumulative total to 48. The production database contains 3,444 successful LLM classifications and 20 locally classified blank comments. The 346 request attempts refer to the actual production processing run, not the simulated sequential-delivery tests. The quota reduction is measured against 3,444 individual requests.

## Milestone 3 — openFDA API Enrichment

### AI mistake: Multiline Python code provided for an interactive interpreter

**AI suggestion:** Execute a multiline API-testing loop directly inside the Python 3.11 interactive interpreter.

**Problem:** Blank lines inside the pasted loop terminated the interactive code block prematurely. This resulted in repeated `IndentationError` messages and prevented the remaining API tests from executing.

**Correction:** Moved the complete API-testing logic into a standalone Python script named `test_fda_api.py`.

Running the script directly from PowerShell successfully tested all three product ingredients, the diphenhydramine base ingredient and a nonexistent ingredient.

**Lesson learned:** Longer Python examples should be supplied as executable script files when working with the standard Python interactive interpreter.

### AI-assisted design decision: Ingredient normalization

The original product data includes active ingredient names combined with dosage or concentration information.

Instead of using a general-purpose text-removal algorithm, an explicit ingredient mapping was implemented for the supplied products.

Real API testing also showed different matching report counts for diphenhydramine and diphenhydramine hydrochloride.

Adding these counts together could double-count overlapping reports. The implementation therefore uses the exact hydrochloride salt name to match the supplied product formulation.

This narrow search strategy is documented as a limitation rather than presented as comprehensive ingredient coverage.

### AI-assisted error-handling verification

The API was tested using a deliberately nonexistent ingredient.

The real response returned HTTP 404 with the error code `NOT_FOUND` and the message `No matches found!`.

The production implementation distinguishes this confirmed no-results response from unrelated HTTP failures.

Confirmed no-results responses are stored with a count of zero. Failed requests are stored with a NULL count and explicit error information.

This prevents misleading safety reporting when external data is unavailable.

### AI-assisted caching design

The application uses a seven-day cache lifetime to avoid unnecessary requests.

Automated tests verified cache reuse, expiration, changed ingredients, failed requests, failure recovery, confirmed zero-result responses and forced refresh.

A known limitation is that failed refreshes replace previously successful snapshots. Historical snapshot preservation is documented as a future improvement.

### Verification summary

All AI-assisted implementation changes were tested using mocked HTTP responses, in-memory SQLite databases and real openFDA API requests.

The 31 FDA-related automated test scenarios passed.

All 79 automated test scenarios across the project passed during regression testing.

The complete delivery pipeline was verified against the production database. Replaying an unchanged delivery required zero Gemini requests and zero openFDA requests while preserving all existing classifications and enrichment records.

## Milestone 4 — CSV Export

### AI-assisted design decision: Strict export completeness

The exporter uses a LEFT JOIN from comments to classifications rather than selecting only existing classification records.

This prevents missing classifications from being silently excluded from the final deliverable.

The implementation also compares SHA-256 fingerprints of current comment texts against stored classification fingerprints.

Automated tests verified that missing, failed, outdated and inconsistent classifications prevent final export.

### AI-assisted design decision: Safe file replacement

Instead of writing directly to the final CSV, the exporter first writes a complete temporary file.

The destination file is replaced only after successful writing.

Automated testing confirmed that an existing CSV remains unchanged when classification validation fails.

The remaining limitation is that operating-system write failures and locked files have not been explicitly simulated.

### AI-assisted design decision: Independent export and FDA enrichment

The CSV export does not depend on openFDA results.

A recorded FDA enrichment failure therefore does not prevent exporting otherwise complete and valid classifications.

Incomplete comment classifications, however, prevent a new final CSV from being generated.

The pipeline reports failures and warns when an existing output file may represent an older database snapshot.

### Verification summary

All 13 automated CSV export test scenarios passed.

The production CSV contains 3,464 unique comment IDs, the five required columns and 234 possible side-effect flags.

Every exported row was compared against the current SQLite database.

Repeated exports and custom output location tests produced identical SHA-256 hashes.

The complete four-phase delivery pipeline was verified successfully with zero additional Gemini or openFDA API requests.

The filename mismatch was identified during final assignment review and is documented in Milestone 6 below.

## Milestone 5 — Dashboard Development

### AI mistake: Deprecated Streamlit parameters

The initial AI-generated dashboard used `use_container_width=True` for Streamlit components.

When executed using the installed Streamlit version, the application worked but produced deprecation warnings.

The warning recommended replacing the deprecated parameter with `width="stretch"`.

Correction:

- Replaced deprecated parameters with the supported width argument.
- Continued testing dashboard functionality using the installed Streamlit version.

Lesson learned:

AI-generated framework code may rely on older API conventions. Terminal warnings and actual runtime behaviour should be checked instead of assuming generated code uses the latest supported syntax.

### Integration correction: Duplicate dashboard execution and unused export protection

During integration of the styling changes, inspection of the supplied dashboard source identified a duplicated application execution block and a spreadsheet protection function that was defined but not applied to the review export. A replacement file was supplied to remove the duplicate block, apply the protection and clarify the scope of the product filter. These were integration issues identified during AI-assisted development; their precise authorship was not established. The later data-layer regression tests passed, but they do not independently verify browser execution or the CSV mitigation.

### AI-assisted architecture decision

The dashboard was implemented using Streamlit, Pandas and Plotly instead of introducing a separate JavaScript frontend and REST API.

This decision reduced implementation complexity and enabled direct read-only access to the existing SQLite database.

Database queries and aggregation were separated into dashboard_data.py to keep presentation logic independent of data-processing logic.

### Safety and data-quality considerations

The dashboard preserves comments with unresolved relationships and excludes outdated or invalid classifications from current sentiment statistics.

Possible side-effect signals remain visible for human assessment.

Expired FDA results are not presented as current report counts.

Supplementary review exports include spreadsheet formula-injection mitigation, although this is not a universal guarantee across spreadsheet applications.

### Verification

All 18 dashboard data-access test scenarios passed.

The complete regression suite passed 110 numbered test scenarios across ten verification scripts.

Automated tests verified filtering, aggregation, review queue completeness, FDA freshness handling and database integrity.

Manual browser verification was used during frontend development. Automated browser testing and persistent reviewer decisions remain possible future improvements.

## Milestone 6 — Final Submission Preparation

### AI mistake: Incorrect required CSV filename

AI-assisted implementation originally generated `output/classifications.csv` rather than the explicitly required `output/classified_comments.csv`.

Correction: Updated the exporter, pipeline, dashboard download, tests and documentation. Regenerated the required file, verified all 3,464 rows against SQLite and confirmed identical SHA-256 hashes before deleting the obsolete file. All 13 export tests passed again. Commit `9555407` records the correction.

Lesson learned: Exact deliverable names should be checked directly against the assignment before implementation and again before submission.

### AI mistake: Incomplete openFDA requirement

The initial AI-assisted implementation retrieved total ingredient-matching report counts but omitted the requested most-reported side effects. A total alone does not identify which events are reported.

Correction: Tested the openFDA count parameter `patient.reaction.reactionmeddrapt.exact` for each ingredient, then added two relational tables and an independent `fda_reactions.py` module. Stored ten ranked terms per ingredient (30 rows), validated API results, and implemented atomic snapshot replacement and seven-day caching. Integrated the new functionality into the main pipeline, standalone FDA utility and dashboard without reclassifying comments.

Verification: All three live reaction requests succeeded; replay reused three cached reaction snapshots without requests. Fourteen new mocked reaction scenarios passed, as did the 31 existing FDA tests and 18 existing dashboard tests. The full pipeline replay returned exit code 0 with no external requests and an unchanged CSV hash. The standalone utility reused six cached results with exit code 0. Direct dashboard data loading returned three fresh reaction snapshots and 30 rows. The new browser charts still require final visual confirmation.

Lesson learned: Requirements should be traced to specific outputs and acceptance tests. Reported reaction terms are not confirmed side effects caused by a particular product; the source can include off-label use and ineffective treatment.

### Final preparation and limitations

A preliminary Git credential audit found no tracked `.env` or matching Google API key patterns in inspected history. This does not guarantee absence of all secrets. A separate clean Windows environment installed dependencies, passed dependency checks and ran the earlier demonstration dashboard without an API key. An initial activation mistake caused dependency changes in the global Python environment; testing was repeated in the correctly activated isolated environment. Global dependency conflicts were not repaired as part of this project.

The final reaction-enhanced database and CSV are intended for inclusion in GitHub. Final regression rerun, screenshot refresh, repository inclusion, remote access and submission email remain to be confirmed.

## Verification Summary by Milestone

| Milestone                                         | Numbered test scenarios passed | Cumulative total | Status                                      |
| ------------------------------------------------- | -----------------------------: | ---------------: | ------------------------------------------- |
| 1 — Data ingestion                                |                              6 |                6 | Verified                                    |
| 2 — LLM classification and batching               |                             42 |               48 | Verified                                    |
| 3 — openFDA enrichment                            |                             31 |               79 | Verified                                    |
| 4 — CSV export                                    |                             13 |               92 | Verified                                    |
| 5 — Dashboard data layer                          |                             18 |              110 | Verified                                    |
| 6 — Reaction extension and submission preparation |                             14 |              124 | Reaction tests verified; submission pending |

All ten original verification scripts passed in the full regression run on 6 December 2026. The additional reaction verification script passed later, bringing the development total to 124 scenarios across eleven scripts. A single final rerun of all eleven scripts after the extension is still pending. These are numbered test scenarios, some containing multiple assertions. Mocked API tests do not represent real external requests. Passing tests establish the tested software behaviour, not perfect classification accuracy, clinical validity or complete browser coverage.
