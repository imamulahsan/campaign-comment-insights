
import csv
import sqlite3
from pathlib import Path

from classifier import calculate_text_hash


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "campaigns.db"
SAMPLE_PATH = BASE_DIR / "data" / "labelled_sample.csv"


def percentage(correct, total):
    """Return a formatted percentage."""

    if total == 0:
        return "N/A"

    return f"{correct / total * 100:.2f}%"


def parse_boolean(value):
    """Convert CSV boolean values into Python booleans."""

    value = value.strip().lower()

    if value in ("true", "1"):
        return True

    if value in ("false", "0"):
        return False

    raise ValueError(f"Invalid boolean value: {value}")


def evaluate():

    with SAMPLE_PATH.open(
        encoding="utf-8-sig",
        newline=""
    ) as file:

        samples = list(csv.DictReader(file))

    connection = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )

    connection.row_factory = sqlite3.Row

    try:

        evaluated = 0

        topic_correct = 0
        sentiment_correct = 0
        flag_correct = 0
        exact_match = 0

        true_positive = 0
        true_negative = 0
        false_positive = 0
        false_negative = 0

        skipped = []
        mismatches = []

        for sample in samples:

            comment_id = sample["comment_id"]

            row = connection.execute("""
                SELECT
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
                WHERE c.comment_id = ?
            """, (comment_id,)).fetchone()

            # Ensure the comment exists
            if row is None:

                skipped.append((
                    comment_id,
                    "Comment not found"
                ))

                continue

            # Do not compare different comment versions
            if sample["comment_text"] != row["comment_text"]:

                skipped.append((
                    comment_id,
                    "Reference text differs from current text"
                ))

                continue

            # Ensure a completed classification exists
            if row["status"] not in ("success", "blank"):

                skipped.append((
                    comment_id,
                    "Classification unavailable"
                ))

                continue

            # Reject outdated classifications
            if row["text_hash"] != calculate_text_hash(
                row["comment_text"]
            ):

                skipped.append((
                    comment_id,
                    "Classification fingerprint is outdated"
                ))

                continue

            expected_topic = sample["topic"]
            expected_sentiment = sample["sentiment"]

            expected_flag = parse_boolean(
                sample["side_effect_flag"]
            )

            predicted_topic = row["topic"]
            predicted_sentiment = row["sentiment"]

            predicted_flag = bool(
                row["side_effect_flag"]
            )

            evaluated += 1

            topic_match = (
                expected_topic == predicted_topic
            )

            sentiment_match = (
                expected_sentiment == predicted_sentiment
            )

            flag_match = (
                expected_flag == predicted_flag
            )

            topic_correct += int(topic_match)
            sentiment_correct += int(sentiment_match)
            flag_correct += int(flag_match)

            if topic_match and sentiment_match and flag_match:
                exact_match += 1

            # Side-effect confusion matrix
            if expected_flag and predicted_flag:
                true_positive += 1

            elif not expected_flag and not predicted_flag:
                true_negative += 1

            elif not expected_flag and predicted_flag:
                false_positive += 1

            else:
                false_negative += 1

            # Record disagreements for manual inspection
            if not (
                topic_match
                and sentiment_match
                and flag_match
            ):

                mismatches.append({
                    "comment_id": comment_id,
                    "comment_text": row["comment_text"],
                    "expected_topic": expected_topic,
                    "predicted_topic": predicted_topic,
                    "expected_sentiment": expected_sentiment,
                    "predicted_sentiment": predicted_sentiment,
                    "expected_flag": expected_flag,
                    "predicted_flag": predicted_flag,
                    "reason": row["reason"]
                })

        print("\n--- EVALUATION OVERVIEW ---")

        print(f"Reference samples: {len(samples)}")
        print(f"Evaluated samples: {evaluated}")
        print(f"Skipped samples: {len(skipped)}")

        print("\n--- CLASSIFICATION ACCURACY ---")

        print(
            "Topic accuracy:",
            percentage(topic_correct, evaluated),
            f"({topic_correct}/{evaluated})"
        )

        print(
            "Sentiment accuracy:",
            percentage(sentiment_correct, evaluated),
            f"({sentiment_correct}/{evaluated})"
        )

        print(
            "Side-effect flag accuracy:",
            percentage(flag_correct, evaluated),
            f"({flag_correct}/{evaluated})"
        )

        print(
            "Exact match accuracy:",
            percentage(exact_match, evaluated),
            f"({exact_match}/{evaluated})"
        )

        print("\n--- SIDE-EFFECT EVALUATION ---")

        print(f"True positives: {true_positive}")
        print(f"True negatives: {true_negative}")
        print(f"False positives: {false_positive}")
        print(f"False negatives: {false_negative}")

        precision = percentage(
            true_positive,
            true_positive + false_positive
        )

        recall = percentage(
            true_positive,
            true_positive + false_negative
        )

        f1_score = percentage(
            2 * true_positive,
            2 * true_positive
            + false_positive
            + false_negative
        )

        print(f"Precision: {precision}")
        print(f"Recall: {recall}")
        print(f"F1 score: {f1_score}")

        print("\n--- SKIPPED SAMPLES ---")

        if not skipped:
            print("None")

        for comment_id, reason in skipped:
            print(f"{comment_id}: {reason}")

        print("\n--- CLASSIFICATION MISMATCHES ---")

        if not mismatches:
            print("None")

        for item in mismatches:

            print(f"\nComment: {item['comment_id']}")
            print(f"Text: {item['comment_text']}")

            print(
                f"Topic: expected={item['expected_topic']}, "
                f"predicted={item['predicted_topic']}"
            )

            print(
                f"Sentiment: "
                f"expected={item['expected_sentiment']}, "
                f"predicted={item['predicted_sentiment']}"
            )

            print(
                f"Side-effect flag: "
                f"expected={item['expected_flag']}, "
                f"predicted={item['predicted_flag']}"
            )

            print(f"LLM reason: {item['reason']}")

            if (
                item["expected_flag"]
                and not item["predicted_flag"]
            ):
                print("WARNING: Missed possible side effect")

        print("\n--- SAFETY SUMMARY ---")

        if evaluated == 0:
            print("No matching samples were evaluated.")

        elif true_positive + false_negative == 0:
            print("No reference side-effect cases to evaluate.")

        elif false_negative == 0:
            print(
                "No reference side-effect cases missed "
                "in the evaluated sample."
            )

        else:
            print(
                f"WARNING: {false_negative} possible "
                "side-effect cases were missed."
            )

        print("\nEvaluation completed.")

    finally:
        connection.close()


if __name__ == "__main__":
    evaluate()
