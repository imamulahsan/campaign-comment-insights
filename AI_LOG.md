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
