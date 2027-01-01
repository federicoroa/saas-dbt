"""Export an answer-free challenge for an external LLM planner."""
import json
from pathlib import Path

from analytics.service import catalog

HERE = Path(__file__).parent


def build_prompt():
    cases = json.loads((HERE / "cases.json").read_text())
    questions = [{"id": case["id"], "question": case["question"]} for case in cases]
    metrics = [
        {key: entry[key] for key in ("name", "description", "allowed_grains", "feature_breakdown")}
        for entry in catalog()
    ]
    return (
        "Translate each question into a governed query plan using only the catalog below. "
        "Do not execute SQL or return numerical answers. Use inclusive YYYY-MM-DD dates, "
        "complete calendar months for MRR, and day or month grain as supported. "
        "Return only one JSON object keyed by question ID. Each value must contain exactly "
        "metric (catalog name), start, end, grain, by_feature (boolean). If a question cannot "
        "be answered using the catalog, return null for that ID.\n\n"
        "Metric catalog:\n" + json.dumps(metrics, indent=2) +
        "\n\nQuestions:\n" + json.dumps(questions, indent=2)
    )


if __name__ == "__main__":
    print(build_prompt())
