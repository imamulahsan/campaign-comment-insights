
import csv
import tempfile

from pathlib import Path

from classifier import (
    calculate_text_hash,
    validate_classification
)


BASE_DIR = Path(__file__).resolve().parent

DEFAULT_OUTPUT_PATH = (
    BASE_DIR / "output" / "classified_comments.csv"
)


CSV_COLUMNS = [
    "comment_id",
    "topic",
    "sentiment",
    "side_effect_flag",
    "reason"
]


def get_export_rows(connection):
    """Retrieve and validate current comment classifications."""

    rows = connection.execute("""
        SELECT
            c.comment_id,
            c.comment_text,
            cl.text_hash,
            cl.topic,
            cl.sentiment,
            cl.side_effect_flag,
            cl.reason,
            cl.status
        FROM comments AS c

        LEFT JOIN classifications AS cl
            ON c.comment_id = cl.comment_id

        ORDER BY c.comment_id
    """).fetchall()

    export_rows = []

    invalid_comments = []

    for row in rows:

        (
            comment_id,
            comment_text,
            stored_hash,
            topic,
            sentiment,
            side_effect_flag,
            reason,
            status
        ) = row

        # Reject missing or failed classifications.
        if status not in ("success", "blank"):

            invalid_comments.append(
                comment_id
            )

            continue

        # Reject outdated classifications.
        current_hash = calculate_text_hash(
            comment_text
        )

        if stored_hash != current_hash:

            invalid_comments.append(
                comment_id
            )

            continue

        # Validate the stored boolean value.
        if side_effect_flag not in (0, 1):

            invalid_comments.append(
                comment_id
            )

            continue

        result = {
            "topic": topic,
            "sentiment": sentiment,
            "side_effect_flag": bool(
                side_effect_flag
            ),
            "reason": reason
        }

        # Reuse the existing classification validator.
        try:

            validated = validate_classification(
                result
            )

        except ValueError:

            invalid_comments.append(
                comment_id
            )

            continue

        # Reject inconsistent stored classifications
        # rather than silently correcting them.
        if (
            validated["topic"] != topic
            or validated["side_effect_flag"]
            != bool(side_effect_flag)
        ):

            invalid_comments.append(
                comment_id
            )

            continue

        export_rows.append({
            "comment_id": comment_id,
            "topic": topic,
            "sentiment": sentiment,
            "side_effect_flag": (
                "true"
                if side_effect_flag == 1
                else "false"
            ),
            "reason": reason
        })

    if invalid_comments:

        examples = ", ".join(
            invalid_comments[:10]
        )

        raise ValueError(
            f"Cannot export: "
            f"{len(invalid_comments)} comments "
            f"have missing, failed, outdated "
            f"or invalid classifications. "
            f"Example IDs: {examples}"
        )

    return export_rows


def export_classifications(
    connection,
    output_path=DEFAULT_OUTPUT_PATH
):
    """Export current classifications to a UTF-8 CSV file."""

    output_path = Path(output_path)

    # Validate all rows before writing any file.
    rows = get_export_rows(connection)

    if not rows:

        raise ValueError(
            "Cannot export: no comments found"
        )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_path = None

    try:

        # Write to a temporary file first.
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=output_path.parent,
            prefix=".classifications_",
            suffix=".tmp",
            delete=False
        ) as file:

            temporary_path = Path(file.name)

            writer = csv.DictWriter(
                file,
                fieldnames=CSV_COLUMNS
            )

            writer.writeheader()

            writer.writerows(rows)

        # Replace the final file only after
        # the complete CSV has been written.
        temporary_path.replace(output_path)

    finally:

        # Remove temporary files after failures.
        if (
            temporary_path is not None
            and temporary_path.exists()
        ):

            temporary_path.unlink()

    side_effect_count = sum(
        row["side_effect_flag"] == "true"
        for row in rows
    )

    summary = {
        "exported": len(rows),
        "side_effects": side_effect_count,
        "output_path": str(output_path.resolve())
    }

    print("\n--- CSV export summary ---")

    print(f"Exported comments: {summary['exported']}")

    print(
        f"Possible side effects: "
        f"{summary['side_effects']}"
    )

    print(f"Output file: {summary['output_path']}")

    return summary
