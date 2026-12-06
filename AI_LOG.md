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

## Corrections and refinements

### 1. Timestamp normalization needed additional formats

The initial timestamp normalization function supported only standard year-month-day timestamps with hours and minutes or seconds.

This was sufficient for the posts in Delivery 1 but not for all comment records.

Inspection of the comment data identified additional timestamp representations, including German dates, US dates, ISO timestamps and Unix timestamps.

The function was extended to support these formats. I verified the conversions individually in PowerShell before importing the comments.

### 2. Campaign budget required special number handling

The initial database design used a REAL column for campaign budgets.

However, inspecting the actual campaigns CSV revealed the value `25.000`.

Direct conversion using Python's float function would produce 25.0 instead of the likely intended value of 25,000 EUR.

A normalization function was introduced to recognize the observed German thousands separator format.

I verified that the function returned 25000.0 and checked the stored C04 campaign record.

This interpretation remains a documented assumption.

## Verification

AI-generated implementation suggestions were checked through local execution, SQL queries and automated tests.

The import pipeline successfully processed both deliveries, including repeated imports and reprocessing the older delivery.

Complete database comment snapshots were compared to verify that replaying deliveries did not revert edited comments.

## Remaining log entries

Further AI mistakes and corrections will be recorded as they occur during the implementation of LLM classification, openFDA integration and the web dashboard.

Milestone 2 — LLM Classification

AI mistake: Non-portable dependency file generation

AI suggestion: Generate requirements.txt using PowerShell output redirection:

python -m pip freeze > requirements.txt

Problem: Git treated the generated requirements file as binary because of its encoding. This reduced portability and prevented normal text-based Git diffs.

Correction: Regenerated the dependency file using explicit UTF-8 encoding:

python -m pip freeze | Out-File -Encoding utf8 requirements.txt

Verified dependency compatibility with python -m pip check and committed the encoding correction.

Lesson learned: AI-generated terminal commands should account for differences between operating systems and shells.

AI design limitation: Individual API requests exceeded practical quota constraints

Initial AI suggestion: Send one comment per Gemini API request.

Problem: The combined dataset contained 3,444 nonblank comments. The configured API quota allowed only 500 requests per day, making individual requests impractical within the assignment timeframe.

Correction: Implemented batch classification with ten comments per request, structured JSON arrays and strict comment-ID validation. Added request pacing and persistent failure recovery.

The completed production run required 346 application-level request attempts, including one failed batch attempt, representing approximately 89.95% fewer requests than individual classification.

Lesson learned: External service constraints should be checked early when designing an application that depends on an API.

AI classification limitation: Returning symptoms interpreted as side effects

Observed model output: Gemini classified comments such as CM000015, describing burning returning after approximately 20 minutes, as possible side effects.

Problem: The comment may describe temporary effectiveness rather than a new adverse reaction. Similar potentially unnecessary flags were observed for returning itching.

Response: Manually inspected the classifications and retained the conservative flags for human review because the assignment prioritizes avoiding missed adverse reactions.

A complete prompt revision and reclassification were not performed. The limitation is documented for future improvement.

Lesson learned: Structurally valid LLM responses can still contain semantic classification errors. Human review and representative evaluation remain necessary.

AI explanation limitation: Unsupported contextual inference

Observed model output: For CM000012, the model described a recommendation based on a television advertisement.

Problem: The original comment stated that the user had seen the product or content on television but did not explicitly identify it as an advertisement.

Response: Identified the unsupported inference during manual review and documented it as a limitation. The original classification was retained.

Lesson learned: LLM-generated explanations should be grounded in the supplied text and should not introduce unnecessary assumptions.

Verification approach

All AI-assisted implementation changes were tested locally. Automated tests used in-memory SQLite databases and mocked API responses.

Real API smoke tests, full dataset processing, interruption recovery, database integrity checks and labelled-sample evaluation were used to verify application behaviour.

The evaluation achieved complete agreement with the reference labels on 18 comparable samples. Two samples were excluded because their reference text differed from the current stored text. The small evaluation sample does not guarantee equivalent performance on the entire dataset.
