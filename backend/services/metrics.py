import re
import textstat
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer


def get_readability_and_tone(text: str):
    analyzer = SentimentIntensityAnalyzer()
    sentiment = analyzer.polarity_scores(text[:10000])  # Cap for speed

    return {
        "grade_level": textstat.text_standard(text),
        "reading_ease": textstat.flesch_reading_ease(text),
        "academic_tone_score": sentiment["compound"],
    }


def check_citation_gaps(text: str, extracted_claims: list):
    # Citation feature deprecated in UI; keep function for backward compatibility.
    citation_pattern = re.compile(r"\[\d+(?:,\s*\d+)*\]|\([A-Za-z\s]+(?:et al\.)?,?\s*\d{4}\)")
    gaps_found = []

    paragraphs = text.split("\n\n")
    for claim in extracted_claims:
        for p in paragraphs:
            if claim[:50] in p:
                if not citation_pattern.search(p):
                    gaps_found.append(claim)
                break

    return gaps_found


def _pretty_name(key: str) -> str:
    return key.replace("_", " ").title()


def calculate_dynamic_trust_score(metrics: dict) -> dict:
    """Calculates final score out of 10 based on up to 6 parameters dynamically.

    Returns extra fields so the frontend can:
    - display the exact normalized-weight formula used
    - draw a pie chart of contribution by criterion
    - handle cases where only 4/5/6 criteria exist
    """

    BASE_WEIGHTS = {
        "originality": 0.25,
        "authorship": 0.20,
        "perplexity": 0.15,
        "fact_accuracy": 0.20,
        "structural_flow": 0.10,
        "citation_density": 0.10,
    }

    active = []
    active_weight_sum = 0.0

    for key, weight in BASE_WEIGHTS.items():
        val = metrics.get(key)
        if val is None:
            continue
        try:
            numeric_val = float(val)
        except Exception:
            continue
        active.append({"key": key, "label": _pretty_name(key), "value": numeric_val, "base_weight": weight})
        active_weight_sum += weight

    if active_weight_sum == 0.0 or not active:
        return {
            "score": 0.0,
            "grading_scale": "N/A",
            "criteria": [],
            "formula": "No rubric parameters were available to score.",
            "breakdown": [],
        }

    total_score = 0.0
    breakdown = []

    for item in active:
        normalized_weight = item["base_weight"] / active_weight_sum
        contribution = item["value"] * normalized_weight
        total_score += contribution

        breakdown.append(
            {
                "key": item["key"],
                "label": item["label"],
                "value": round(item["value"], 2),
                "normalized_weight": round(normalized_weight, 4),
                "contribution": round(contribution, 3),
            }
        )

    score = round(total_score, 1)

    if score >= 8.5:
        grade = "A (Highly Reliable)"
    elif score >= 7.0:
        grade = "B (Good Integrity)"
    elif score >= 5.0:
        grade = "C (Needs Review)"
    else:
        grade = "D (High Risk)"

    # Human-readable formula string (dynamic subset)
    # Example: Score = (Originality×0.294) + (Authorship×0.235) + ...
    formula_terms = [f"({b['label']}×{b['normalized_weight']:.3f})" for b in breakdown]
    formula = "Score = " + " + ".join(formula_terms)

    return {
        "score": score,
        "grading_scale": grade,
        "criteria": [b["label"] for b in breakdown],
        "formula": formula,
        # Pie chart can use either normalized_weight or contribution; send both.
        "breakdown": breakdown,
    }