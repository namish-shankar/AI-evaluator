import json
import os
import re
import base64
from io import BytesIO
import google.genai as genai
from google.genai import types
from utils.config import get_gemini_api_key

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except Exception:
    plt = None


MODEL_CANDIDATES = [
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
]


def _to_float(value: str) -> float:
    try:
        return float(str(value).replace(",", "").strip())
    except Exception:
        return 0.0


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _extract_report_metrics(text: str, result_dict: dict) -> dict:
    corpus = " ".join([
        text or "",
        result_dict.get("summary", ""),
        " ".join(result_dict.get("key_findings") or []),
    ])

    dataset_matches = re.findall(r"(\d+(?:\.\d+)?)\s+(?:datasets?|benchmarks?)", corpus, flags=re.IGNORECASE)
    sample_matches = re.findall(r"(\d{1,3}(?:,\d{3})+|\d+)\s+(?:samples?|records?|rows?|images?|instances?)", corpus, flags=re.IGNORECASE)
    metric_matches = re.findall(
        r"(?:accuracy|f1|precision|recall|auc|mcc|bleu|rouge)[^\d%]{0,25}(\d+(?:\.\d+)?)\s*%",
        corpus,
        flags=re.IGNORECASE,
    )

    dataset_count = int(_to_float(max(dataset_matches, default="0")))
    sample_count = int(_to_float(max(sample_matches, default="0")))
    best_metric_percent = _clamp(max([_to_float(m) for m in metric_matches], default=0.0))

    has_train_val_test = bool(re.search(r"train(?:ing)?\s*/\s*val(?:idation)?\s*/\s*test", corpus, flags=re.IGNORECASE))
    has_baseline = bool(re.search(r"baseline|comparison", corpus, flags=re.IGNORECASE))
    has_variance = bool(re.search(r"std(?:\.|\s*dev)?|confidence interval|\+/-", corpus, flags=re.IGNORECASE))

    return {
        "dataset_count": dataset_count,
        "sample_count": sample_count,
        "best_metric_percent": best_metric_percent,
        "has_train_val_test": has_train_val_test,
        "has_baseline": has_baseline,
        "has_variance": has_variance,
    }


def _is_nonzero_number(value) -> bool:
    try:
        return float(value) != 0.0
    except Exception:
        return False


def _filter_table_data(table_data: dict) -> dict:
    """Remove empty/placeholder rows so the frontend never renders empty fields."""
    if not isinstance(table_data, dict):
        return None

    columns = table_data.get("columns")
    rows = table_data.get("rows")
    if not isinstance(columns, list) or not isinstance(rows, list):
        return None

    def _cell_is_placeholder(s: str) -> bool:
        v = (s or "").strip().lower()
        if not v:
            return True
        if v in {"n/a", "na", "none", "null", "-", "0", "0.0"}:
            return True
        if "no findings" in v:
            return True
        if "manual review" in v and "required" in v:
            return True
        return False

    def row_has_signal(row) -> bool:
        if not isinstance(row, list):
            return False
        for cell in row:
            s = str(cell).strip() if cell is not None else ""
            if _cell_is_placeholder(s):
                continue
            return True
        return False

    cleaned_rows = [row for row in rows if row_has_signal(row)]
    if not cleaned_rows:
        return None

    # If the remaining rows are still effectively placeholders, omit table.
    flat = " ".join([str(c or "") for r in cleaned_rows for c in (r if isinstance(r, list) else [])]).lower()
    if not flat.strip() or "no findings" in flat:
        return None

    # Trim columns to match row width (defensive)
    max_len = max(len(r) for r in cleaned_rows)
    cleaned_columns = columns[:max_len] if isinstance(columns, list) else ["Field", "Value"]

    return {"columns": cleaned_columns, "rows": cleaned_rows}


def _build_dynamic_visual_metrics(metrics: dict) -> list[dict]:
    """Builds UI metrics list only for non-zero, found-in-report fields."""
    if not isinstance(metrics, dict):
        return []

    mapping = {
        "best_metric_percent": ("Best Metric (Accuracy/F1/etc)", lambda v: float(v)),
        "dataset_count": ("Dataset Count", lambda v: min(float(v) / 10.0 * 100.0, 100.0)),
        "sample_count": ("Sample Size", lambda v: min(float(v) / 10000.0 * 100.0, 100.0)),
    }

    out = []
    for key, (label, scaler) in mapping.items():
        val = metrics.get(key)
        if val is None:
            continue
        if key == "best_metric_percent" and (float(val) <= 0.0):
            continue
        if key in {"dataset_count", "sample_count"} and int(val) <= 0:
            continue
        try:
            score = scaler(val)
        except Exception:
            continue
        out.append({"label": label, "value": round(max(0.0, min(100.0, score)), 1)})

    return out


def _build_report_assessment(text: str, result_dict: dict) -> dict:
    metrics = _extract_report_metrics(text, result_dict)

    # Dynamic metrics: only show what exists and is non-zero.
    visual_metrics = _build_dynamic_visual_metrics(metrics)

    # Overall score: keep it stable even if only 1-2 metrics exist.
    overall_score = round(
        sum([m["value"] for m in visual_metrics]) / len(visual_metrics),
        1,
    ) if visual_metrics else 0.0

    strengths = []
    weaknesses = []

    if metrics.get("dataset_count", 0) >= 3:
        strengths.append(f"Covers {metrics['dataset_count']} datasets/benchmarks, which improves generalization confidence.")
    elif metrics.get("dataset_count", 0) > 0:
        weaknesses.append("Limited dataset coverage detected; evaluate on at least 3 datasets/benchmarks.")

    if metrics.get("sample_count", 0) >= 5000:
        strengths.append(f"Large evaluation volume ({metrics['sample_count']} samples/records) suggests stable estimates.")
    elif metrics.get("sample_count", 0) > 0:
        weaknesses.append(f"Only about {metrics['sample_count']} samples/records detected; larger test sets would improve reliability.")

    if metrics.get("best_metric_percent", 0) >= 80:
        strengths.append(f"Strong headline performance detected (best metric around {metrics['best_metric_percent']:.1f}%).")
    elif metrics.get("best_metric_percent", 0) > 0:
        weaknesses.append(f"Moderate model performance detected (best metric around {metrics['best_metric_percent']:.1f}%).")

    if not strengths:
        strengths = ["Manual Review Required: No strong technical signals (datasets/samples/metrics) were detected for a confident strength summary."]
    if not weaknesses:
        weaknesses = ["Manual Review Required: No obvious technical gaps could be inferred from extracted metrics; validate baselines, splits, and error analysis."]

    plot_image = _build_findings_chart(metrics)

    return {
        "overall_score": overall_score,
        "metrics": {
            "dataset_count": int(metrics.get("dataset_count", 0) or 0),
            "sample_count": int(metrics.get("sample_count", 0) or 0),
            "best_metric_percent": round(float(metrics.get("best_metric_percent", 0.0) or 0.0), 1),
        },
        "strengths": strengths,
        "weaknesses": weaknesses,
        "visual_metrics": visual_metrics,
        "plot_image_base64": plot_image,
    }


def _build_metrics_plot_image(visual_metrics: list[dict], overall_score: float) -> str:
    if plt is None or not visual_metrics:
        return ""

    labels = [item.get("label", "Metric") for item in visual_metrics]
    values = [float(item.get("value", 0.0)) for item in visual_metrics]

    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=120)
    bars = ax.bar(labels, values, color=["#38bdf8", "#22c55e", "#f59e0b", "#a78bfa"])

    ax.set_ylim(0, 100)
    ax.set_ylabel("Score (%)")
    ax.set_title(f"Report Quality Metrics (Overall: {overall_score:.1f}/100)")
    ax.grid(axis="y", linestyle="--", alpha=0.25)

    for bar, value in zip(bars, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 1.5,
            f"{value:.1f}%",
            ha="center",
            va="bottom",
            fontsize=9,
        )

    fig.tight_layout()

    buffer = BytesIO()
    fig.savefig(buffer, format="png")
    plt.close(fig)
    buffer.seek(0)

    encoded = base64.b64encode(buffer.read()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _build_findings_chart(metrics: dict) -> str:
    """Build a simple 'Report Profile' chart from extracted metrics (not rubric).

    Expected metrics keys: dataset_count, sample_count, best_metric_percent.
    Returns a data URL (data:image/png;base64,...) or empty string.
    """
    if plt is None:
        return ""

    dataset_count = int(metrics.get("dataset_count") or 0)
    sample_count = int(metrics.get("sample_count") or 0)
    best_metric_percent = float(metrics.get("best_metric_percent") or 0.0)

    # Convert scale into a 0-100 score just for plotting next to performance.
    # Keeps chart readable while still reflecting 'scale' found in the doc.
    scale_score = _clamp((sample_count / 10000.0) * 100.0)

    labels = ["Performance (best %)", "Scale (samples)", "Datasets"]
    values = [
        _clamp(best_metric_percent),
        _clamp(scale_score),
        _clamp((dataset_count / 10.0) * 100.0),
    ]

    fig, ax = plt.subplots(figsize=(7.5, 3.8), dpi=120)
    bars = ax.bar(labels, values, color=["#22c55e", "#38bdf8", "#a78bfa"])

    ax.set_ylim(0, 100)
    ax.set_ylabel("Normalized score (0-100)")
    ax.set_title("Report Profile (extracted from document)")
    ax.grid(axis="y", linestyle="--", alpha=0.25)

    annotations = [
        f"{best_metric_percent:.1f}%" if best_metric_percent else "n/a",
        f"{sample_count:,}" if sample_count else "n/a",
        f"{dataset_count}" if dataset_count else "n/a",
    ]

    for bar, ann in zip(bars, annotations):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 1.5,
            ann,
            ha="center",
            va="bottom",
            fontsize=9,
        )

    fig.tight_layout()
    buffer = BytesIO()
    fig.savefig(buffer, format="png")
    plt.close(fig)
    buffer.seek(0)

    encoded = base64.b64encode(buffer.read()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _extract_numeric_signals(corpus: str) -> dict:
    """Extract numeric signals like accuracy/error/loss/latency etc. from text.

    Returns a dict label->value (float). Only returns NON-ZERO values.
    """
    if not corpus:
        return {}

    signals = {}
    patterns = [
        (r"\baccuracy\b[^\d%]{0,25}(\d+(?:\.\d+)?)\s*%", "Accuracy (%)"),
        (r"\bf1\b[^\d%]{0,25}(\d+(?:\.\d+)?)\s*%", "F1 (%)"),
        (r"\bprecision\b[^\d%]{0,25}(\d+(?:\.\d+)?)\s*%", "Precision (%)"),
        (r"\brecall\b[^\d%]{0,25}(\d+(?:\.\d+)?)\s*%", "Recall (%)"),
        (r"\berror\b[^\d%]{0,25}(\d+(?:\.\d+)?)\s*%", "Error (%)"),
        (r"\bloss\b[^\d]{0,25}(\d+(?:\.\d+)?)\b", "Loss"),
        (r"\blatency\b[^\d]{0,25}(\d+(?:\.\d+)?)\s*(ms|milliseconds|s|sec|seconds)\b", "Latency"),
        (r"\bthroughput\b[^\d]{0,25}(\d+(?:\.\d+)?)\s*(?:req/s|rps|samples/s|items/s)\b", "Throughput"),
        (r"\bepochs?\b[^\d]{0,25}(\d+(?:\.\d+)?)\b", "Epochs"),
        (r"\bbatch\s*size\b[^\d]{0,25}(\d+(?:\.\d+)?)\b", "Batch size"),
        (r"\blearning\s*rate\b[^\d]{0,25}(\d+(?:\.\d+)?(?:e-?\d+)?)\b", "Learning rate"),
        (r"\bparameters\b[^\d]{0,25}(\d{1,3}(?:,\d{3})+|\d+)\b", "#Parameters"),
    ]

    for pat, label in patterns:
        for m in re.finditer(pat, corpus, flags=re.IGNORECASE):
            raw = m.group(1)
            try:
                val = float(str(raw).replace(",", ""))
            except Exception:
                continue
            if val == 0:
                continue

            if label in signals:
                signals[label] = max(signals[label], val)
            else:
                signals[label] = val

    # Remove any accidental zeros
    signals = {k: v for k, v in signals.items() if float(v) != 0.0}
    return signals


def _build_numeric_bar_chart_base64(signals: dict) -> str:
    """Bar chart for any detected numeric signals (non-zero only).

    Requirements:
    - only signals extracted from the report content
    - plot only non-zero values
    - keep readable across very small/very large values (auto scaling)
    """
    if plt is None or not isinstance(signals, dict):
        return ""

    items = []
    for k, v in signals.items():
        try:
            fv = float(v)
        except Exception:
            continue
        if fv == 0.0:
            continue
        if not str(k).strip():
            continue
        items.append((str(k), fv))

    if not items:
        return ""

    # Sort by magnitude (largest first) and cap to keep chart readable.
    items.sort(key=lambda x: abs(x[1]), reverse=True)
    items = items[:14]

    labels = [k for k, _ in items]
    values = [v for _, v in items]

    vmax = max(abs(v) for v in values) if values else 1.0
    vmin_nonzero = min(abs(v) for v in values if v != 0) if values else 1.0

    # Auto-size: more rows => taller chart.
    fig_h = max(3.2, 0.42 * len(values) + 1.0)
    fig_w = 9.5

    fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=140)

    # If dynamic range is huge, use log scale for visibility.
    dynamic_range = (vmax / max(vmin_nonzero, 1e-9)) if vmin_nonzero else 1.0
    use_log = dynamic_range >= 1e4 and all(v > 0 for v in values)

    y = list(range(len(labels)))
    bars = ax.barh(y, values, color="#0ea5e9")

    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=10)
    ax.invert_yaxis()

    if use_log:
        ax.set_xscale("log")
        ax.set_xlabel("Value (log scale)")
    else:
        ax.set_xlabel("Value")

    ax.set_title("Numeric Signals extracted from report (non-zero)")
    ax.grid(axis="x", linestyle="--", alpha=0.25)

    # Annotate bars with compact formatting; keep inside bounds.
    for bar, v in zip(bars, values):
        try:
            if abs(v) >= 1_000_000:
                ann = f"{v/1_000_000:.2f}M"
            elif abs(v) >= 1_000:
                ann = f"{v/1_000:.2f}K"
            elif abs(v) < 1 and v != 0:
                ann = f"{v:.4g}"
            else:
                ann = f"{v:.3g}"
        except Exception:
            ann = str(v)

        ax.text(
            bar.get_width(),
            bar.get_y() + bar.get_height() / 2,
            f"  {ann}",
            va="center",
            ha="left",
            fontsize=9,
            color="#0f172a",
        )

    fig.tight_layout()

    buffer = BytesIO()
    fig.savefig(buffer, format="png")
    plt.close(fig)
    buffer.seek(0)

    encoded = base64.b64encode(buffer.read()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _extract_tooling_used(corpus: str) -> list[str]:
    if not corpus:
        return []

    patterns = [
        r"\b(?:gemini|google\s*ai\s*studio|openai|gpt-?4|gpt-?3\.5|claude|llama)\b",
        r"\b(?:pytorch|tensorflow|keras|onnx|tensorrt|opencv|cuda|cudnn)\b",
        r"\b(?:yolo(?:v\d+)?|resnet|efficientnet|vit|roberta|bert|transformer)\b",
        r"\b(?:adamw|adam|sgd|rmsprop|adagrad)\b",
        r"\b(?:fastapi|react|vite|axios|transformers)\b",
    ]

    found = []
    for pat in patterns:
        for m in re.findall(pat, corpus, flags=re.IGNORECASE):
            token = str(m).strip()
            if not token:
                continue
            token_norm = token.lower()
            if token_norm not in [f.lower() for f in found]:
                found.append(token)

    # Limit list size to keep table clean
    return found[:10]


def _extract_structured_tech_facts(corpus: str) -> dict:
    """Extract structured 'table-worthy' technical facts from a report corpus.

    Only returns keys when evidence is found in the text.
    """
    if not corpus:
        return {}

    text = str(corpus)
    out: dict[str, object] = {}

    # 1) LLM / model names
    llm_patterns = [
        r"\bgemini\b",
        r"\bopenai\b",
        r"\bgpt-?4\b",
        r"\bgpt-?3\.5\b",
        r"\bclaude\b",
        r"\bllama\b",
        r"\bmistral\b",
        r"\bqwen\b",
        r"\bbert\b",
        r"\broberta\b",
        r"\byolo(?:v\d+)?\b",
    ]
    llms = []
    for pat in llm_patterns:
        for m in re.findall(pat, text, flags=re.IGNORECASE):
            token = str(m).strip()
            if token and token.lower() not in [x.lower() for x in llms]:
                llms.append(token)
    if llms:
        out["LLM / Models Mentioned"] = ", ".join(llms[:12])

    # 2) Datasets (common public datasets + generic phrasing)
    dataset_patterns = [
        r"\bCOCO\b",
        r"\bImageNet\b",
        r"\bPASCAL\s*VOC\b",
        r"\bOpenImages\b",
        r"\bKITTI\b",
        r"\bMNIST\b",
        r"\bCIFAR-?10\b",
        r"\bCIFAR-?100\b",
        r"\bWIDER\s*FACE\b",
        r"\bCityscapes\b",
        r"\bSQuAD\b",
        r"\bGLUE\b",
        r"\bSuperGLUE\b",
    ]
    datasets = []
    for pat in dataset_patterns:
        for m in re.findall(pat, text, flags=re.IGNORECASE):
            token = str(m).strip()
            if token and token.lower() not in [x.lower() for x in datasets]:
                datasets.append(token)
    # Also allow generic mentions like "X dataset" by capturing nearby words (lightweight)
    generic_ds = re.findall(r"\b([A-Z][A-Za-z0-9\-]{2,30})\s+(?:dataset|benchmarks?)\b", text)
    for token in generic_ds:
        if token and token.lower() not in [x.lower() for x in datasets]:
            datasets.append(token)
    if datasets:
        out["Datasets / Benchmarks"] = ", ".join(datasets[:12])

    # 3) Libraries / frameworks
    lib_patterns = [
        r"\bPyTorch\b",
        r"\bTensorFlow\b",
        r"\bKeras\b",
        r"\bHugging\s*Face\b",
        r"\bTransformers\b",
        r"\bOpenCV\b",
        r"\bONNX\b",
        r"\bTensorRT\b",
        r"\bCUDA\b",
        r"\bcudnn\b",
        r"\bFastAPI\b",
        r"\bReact\b",
        r"\bVite\b",
        r"\bAxios\b",
    ]
    libs = []
    for pat in lib_patterns:
        for m in re.findall(pat, text, flags=re.IGNORECASE):
            token = str(m).strip()
            if token and token.lower() not in [x.lower() for x in libs]:
                libs.append(token)
    if libs:
        out["Libraries / Frameworks"] = ", ".join(libs[:14])

    # 4) API usage (only if explicitly mentioned)
    api_hits = []
    api_patterns = [
        r"\bAPI\b",
        r"\bREST\b",
        r"\bendpoint\b",
        r"\bGoogle\s*AI\s*Studio\b",
        r"\bGemini\s*API\b",
        r"\bOpenAI\s*API\b",
        r"\bClaude\s*API\b",
    ]
    for pat in api_patterns:
        if re.search(pat, text, flags=re.IGNORECASE):
            api_hits.append(re.sub(r"\\s+", " ", pat.replace("\\b", "")).strip())
    if api_hits:
        # Collapse to clean names
        cleaned = []
        for a in api_hits:
            a = a.replace("\\s*", " ")
            a = re.sub(r"\s+", " ", a).strip(" ")
            a = a.replace("\\", "")
            if a and a.lower() not in [x.lower() for x in cleaned]:
                cleaned.append(a)
        out["API Mentioned"] = "Yes"
        out["API / Service"] = ", ".join(cleaned[:8])

    # 5) Training parameters (only if present)
    def _first_match(pat: str) -> str:
        m = re.search(pat, text, flags=re.IGNORECASE)
        return (m.group(1) if m else "").strip()

    lr = _first_match(r"\blearning\s*rate\b\s*[:=]?\s*(\d+(?:\.\d+)?(?:e-?\d+)?)")
    bs = _first_match(r"\bbatch\s*size\b\s*[:=]?\s*(\d+)")
    ep = _first_match(r"\bepochs?\b\s*[:=]?\s*(\d+)")
    opt = _first_match(r"\b(?:optimizer|optimiser)\b\s*[:=]?\s*([A-Za-z0-9\-]+)")

    if lr:
        out["Learning rate"] = lr
    if bs:
        out["Batch size"] = bs
    if ep:
        out["Epochs"] = ep
    if opt and len(opt) <= 30:
        out["Optimizer"] = opt

    return out


# A fallback function to ensure the app doesn't crash if the LLM fails.
# It returns a valid, but minimal, JSON structure.
def _safe_fallback(text: str) -> dict:
    fallback_payload = {
        "summary": "No summary available.",
        "key_findings": [],
        # Omit table_data entirely; frontend should not render placeholder tables.
        "mermaid_flowchart": "",
        "requires_verification": [],
    }
    fallback_payload["report_assessment"] = _build_report_assessment(text, fallback_payload)
    fallback_payload["mermaid_flowchart"] = _build_safe_flowchart(fallback_payload)
    return fallback_payload


def _clean_flowchart_label(value: str) -> str:
    label = re.sub(r"\s+", " ", str(value or "")).strip()
    label = label.replace('"', "'")
    label = label.replace("[", "(").replace("]", ")")
    label = label.replace("{", "(").replace("}", ")")
    label = label.replace("<", "(").replace(">", ")")
    return label[:90] or "Step"


def _build_safe_flowchart(result_dict: dict) -> str:
    summary = _clean_flowchart_label(result_dict.get("summary", "Document Analysis"))
    findings = [
        _clean_flowchart_label(finding)
        for finding in (result_dict.get("key_findings") or [])
        if str(finding).strip()
    ][:4]

    nodes = [
        ("N1", "Document Uploaded"),
        ("N2", "Text Extracted"),
        ("N3", "AI Analysis"),
        ("N4", summary),
    ]

    for index, finding in enumerate(findings, start=5):
        nodes.append((f"N{index}", finding))

    nodes.append((f"N{len(nodes) + 1}", "Review Complete"))

    lines = ["graph TD"]
    for left, right in zip(nodes, nodes[1:]):
        lines.append(f'    {left[0]}["{left[1]}"] --> {right[0]}["{right[1]}"]')
    return "\n".join(lines)


def _normalize_flowchart(raw_flowchart: str, result_dict: dict) -> str:
    chart = (raw_flowchart or "").strip()
    chart = re.sub(r"^```(?:mermaid|json)?\s*", "", chart, flags=re.IGNORECASE)
    chart = re.sub(r"\s*```$", "", chart).strip()

    if not chart:
        return _build_safe_flowchart(result_dict)

    if chart.lower().startswith("graph ") and "-->" in chart:
        return chart

    return _build_safe_flowchart(result_dict)


def evaluate_document_with_ai(text: str) -> dict:
    """Sends extracted text to an LLM to get summary, table, and flowchart data."""
    api_key = get_gemini_api_key()
    if not api_key:
        print("Error: No API key found in config.")
        return _safe_fallback(text)

    client = genai.Client(api_key=api_key)

    # Technical-auditor prompt: enforce strict JSON schema and discourage soft facts.
    prompt = f"""
You are a Technical Auditor for an AI Trust Index dashboard.

Return STRICT JSON only, matching this schema exactly. Do not wrap in markdown.
If the document doesn't contain a field, return a safe fallback value (never empty strings except mermaid_flowchart may be empty).

Rules for extraction:
- Focus on engineering/architectural content: models, algorithms, datasets, metrics, hardware, system design, pipelines, experimental setup.
- Ignore all proper nouns, names of people/organizations, locations, dates, historical events.

Schema:
{{
  "summary": "3-5 sentences. If insufficient info, write 'Manual Review Required: ...'",
  "key_findings": ["3-6 bullet-like findings; technical only"],
  "table_data": {{
    "columns": ["Parameter/Metric", "Value/Description"],
    "rows": [["...", "..."], ["...", "..."]]
  }},
  "strengths": ["At least 1 technical advantage"],
  "weaknesses": ["At least 1 technical gap"],
  "mermaid_flowchart": "graph TD\n  A-->B (technical flow only)"
}}

Document Text:
{text[:15000]}
"""

    try:
        response = None
        for model_name in MODEL_CANDIDATES:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                    ),
                )
                break
            except Exception:
                continue

        if response is None:
            raise RuntimeError("No supported Gemini model responded successfully.")

        raw_text = (response.text or "").strip()

        # Defensive cleanup in case model still adds fences.
        raw_text = re.sub(r"^```(?:json|mermaid)?\s*", "", raw_text, flags=re.IGNORECASE).strip()
        raw_text = re.sub(r"\s*```$", "", raw_text).strip()

        result_dict = json.loads(raw_text) if raw_text else {}
        if not isinstance(result_dict, dict):
            result_dict = {}

        # Self-correction / robust fallbacks so UI never breaks
        summary = (result_dict.get("summary") or "").strip()
        if len(summary) < 40:
            result_dict["summary"] = (
                "Manual Review Required: The LLM did not return a complete technical summary. "
                "This report appears to describe methods/metrics, but key details were not reliably extracted."
            )

        key_findings = result_dict.get("key_findings")
        if not isinstance(key_findings, list) or not any(str(x).strip() for x in key_findings):
            # Regex-based minimal findings from text (technical patterns)
            findings = []
            patterns = [
                r"\b(?:accuracy|f1|precision|recall|auc|bleu|rouge)\b[^\n]{0,80}%",
                r"\b(?:roberta|bert|gpt|llama|transformer|cnn|lstm)\b[^\n]{0,120}",
                r"\b(?:dataset|datasets|benchmark|benchmarks)\b[^\n]{0,120}",
                r"\b(?:gpu|cpu|tpu|a100|v100|h100|cuda)\b[^\n]{0,120}",
            ]
            corpus = text.replace("\n", " ")
            for pat in patterns:
                m = re.search(pat, corpus, flags=re.IGNORECASE)
                if m:
                    findings.append(m.group(0).strip())
            result_dict["key_findings"] = (findings[:6] if findings else ["Manual Review Required: No technical findings could be reliably extracted."])

        # Strengths/weaknesses must each contain at least one entry
        strengths = result_dict.get("strengths")
        if not isinstance(strengths, list) or not any(str(x).strip() for x in strengths):
            result_dict["strengths"] = ["Technical strength not confidently extracted; report appears to include methodological discussion."]

        weaknesses = result_dict.get("weaknesses")
        if not isinstance(weaknesses, list) or not any(str(x).strip() for x in weaknesses):
            result_dict["weaknesses"] = ["Technical gap not confidently extracted; verify evaluation setup, datasets, and baselines."]

        table_data = _filter_table_data(result_dict.get("table_data"))
        # If no real table exists, omit it completely (frontend should not render it).
        if table_data is not None:
            result_dict["table_data"] = table_data
        else:
            result_dict.pop("table_data", None)

        # Append tooling used only if a table exists and tooling was found.
        corpus = " ".join([
            text or "",
            result_dict.get("summary", ""),
            " ".join(result_dict.get("key_findings") or []),
        ])
        tooling = _extract_tooling_used(corpus)
        if tooling and isinstance(result_dict.get("table_data"), dict):
            rows = result_dict["table_data"].get("rows")
            if isinstance(rows, list):
                rows.append(["Tooling / Libraries Mentioned", ", ".join(tooling)])

        # Add additional structured facts (only if present) into the table.
        if isinstance(result_dict.get("table_data"), dict):
            facts = _extract_structured_tech_facts(corpus)
            if facts:
                rows = result_dict["table_data"].get("rows")
                if isinstance(rows, list):
                    for k, v in facts.items():
                        # Avoid duplicates if LLM already put it into table
                        row_text = " ".join([str(c or "") for r in rows for c in (r if isinstance(r, list) else [])]).lower()
                        if str(k).lower() in row_text:
                            continue
                        rows.append([k, str(v)])

        result_dict["mermaid_flowchart"] = _normalize_flowchart(result_dict.get("mermaid_flowchart", ""), result_dict)

        assessment = _build_report_assessment(text, result_dict)

        numeric_signals = _extract_numeric_signals(corpus)
        numeric_plot = _build_numeric_bar_chart_base64(numeric_signals)
        if numeric_signals:
            assessment["numeric_signals"] = numeric_signals
        if numeric_plot:
            assessment["numeric_plot_base64"] = numeric_plot

        result_dict["report_assessment"] = assessment

        return result_dict

    except Exception as e:
        print("\n--- LLM Processing Error ---")
        print(f"Error Details: {str(e)}")
        print("----------------------------\n")
        return _safe_fallback(text)