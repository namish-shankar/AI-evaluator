import os
import random
import torch
import re
import math
from transformers import pipeline, GPT2LMHeadModel, GPT2TokenizerFast

try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS

print("Loading RoBERTa AI Detector...")
try:
    ai_detector = pipeline("text-classification", model="Hello-SimpleAI/chatgpt-detector-roberta")
except Exception:
    ai_detector = None

print("Loading Perplexity Model...")
try:
    ppl_tokenizer = GPT2TokenizerFast.from_pretrained("distilgpt2")
    ppl_model = GPT2LMHeadModel.from_pretrained("distilgpt2")
except Exception:
    ppl_model = None


def _safe_ai_probability(res: dict) -> float:
    """Normalize pipeline output to 'probability of AI-generated' in [0,1]."""
    label = (res.get("label") or "").lower()
    score = float(res.get("score") or 0.0)

    if any(k in label for k in ["chatgpt", "ai", "machine", "generated"]):
        return max(0.0, min(1.0, score))

    if any(k in label for k in ["human", "real"]):
        return max(0.0, min(1.0, 1.0 - score))

    return max(0.0, min(1.0, score))


def _split_into_candidate_sentences(text: str) -> list[str]:
    raw = re.split(r"(?<=[.!?])\s+", (text or "").replace("\n", " "))
    return [s.strip() for s in raw if 12 <= len(s.split()) <= 60]


def _example_count_from_ai_probability(ai_percent: int) -> int:
    if ai_percent < 20:
        return 1
    if ai_percent < 40:
        return 2
    if ai_percent < 60:
        return 4
    if ai_percent < 80:
        return 6
    return 8


def _sigmoid(x: float) -> float:
    try:
        return 1.0 / (1.0 + math.exp(-x))
    except Exception:
        return 0.5


def _stylometry_ai_score(text: str) -> float:
    """Heuristic AI-likeness score in [0,1] (free, CPU).

    Signals (approximate):
    - low punctuation diversity
    - low lexical diversity
    - high repetition
    - unusually consistent sentence length

    This is not a classifier, but helps stabilize when RoBERTa saturates or fails.
    """
    t = (text or "").strip()
    if not t:
        return 0.0

    tokens = re.findall(r"\w+", t.lower())
    if len(tokens) < 80:
        return 0.0

    # Lexical diversity
    unique_ratio = len(set(tokens)) / max(1, len(tokens))  # lower can indicate templated text

    # Repetition: top-1 word frequency
    freq = {}
    for w in tokens:
        freq[w] = freq.get(w, 0) + 1
    top1 = max(freq.values()) / max(1, len(tokens))

    # Sentence length variance (lower variance can look AI-ish)
    sents = _split_into_candidate_sentences(t)
    sent_lens = [len(re.findall(r"\w+", s)) for s in sents]
    if len(sent_lens) >= 5:
        mean_len = sum(sent_lens) / len(sent_lens)
        var = sum((x - mean_len) ** 2 for x in sent_lens) / len(sent_lens)
        std = math.sqrt(var)
    else:
        std = 10.0

    # Punctuation density
    punct = len(re.findall(r"[,:;]", t)) / max(1, len(t))

    # Map into [0,1] using a rough logistic blend
    # Lower unique_ratio -> higher AI
    # higher top1 -> higher AI
    # lower std -> higher AI
    x = 0.0
    x += (0.55 - unique_ratio) * 6.0
    x += (top1 - 0.03) * 18.0
    x += (6.0 - std) * 0.35
    x += (0.004 - punct) * 120.0

    return max(0.0, min(1.0, _sigmoid(x)))


def _perplexity_humanlikeness(text: str) -> float:
    """Convert perplexity into a crude human-likeness score in [0,1].

    Lower perplexity can indicate more predictable (often AI) language.
    Returns: humanlikeness (higher means more human-like).
    """
    if not ppl_model or not (text or "").strip():
        return 0.5

    try:
        enc = ppl_tokenizer((text or "")[:2000], return_tensors="pt", truncation=True, max_length=512)
        with torch.no_grad():
            loss = ppl_model(**enc, labels=enc["input_ids"]).loss
            ppl = float(torch.exp(loss).item())
        # Map perplexity into [0,1] (tunable). PPL ~ 20-80 common.
        # Low PPL => more predictable => lower humanlikeness.
        human = (ppl - 15.0) / 65.0
        return max(0.0, min(1.0, human))
    except Exception:
        return 0.5


def analyze_text_authenticity(text: str):
    # 1) RoBERTa chunk scoring
    words = (text or "").split()
    chunks = [" ".join(words[i:i + 300]) for i in range(0, len(words), 300)]

    roberta_scores = []
    heatmap_data = []

    if ai_detector and chunks:
        for chunk in chunks[:15]:
            try:
                res = ai_detector(chunk, truncation=True, max_length=512)[0]
                prob_ai = _safe_ai_probability(res)
                percent = int(round(prob_ai * 100))
                roberta_scores.append(prob_ai)
                heatmap_data.append({"text": chunk, "ai_score": percent})
            except Exception:
                continue

    roberta_ai = sum(roberta_scores) / len(roberta_scores) if roberta_scores else None

    # 2) Perplexity (human-likeness -> convert to AI-likeness)
    human_like = _perplexity_humanlikeness(text)
    ppl_ai = 1.0 - human_like

    # 3) Stylometry heuristics
    style_ai = _stylometry_ai_score(text)

    # Ensemble: weighted average (prefers RoBERTa when available)
    weights = []
    values = []

    if roberta_ai is not None:
        weights.append(0.60)
        values.append(roberta_ai)

    weights.append(0.20)
    values.append(ppl_ai)

    weights.append(0.20)
    values.append(style_ai)

    total_w = sum(weights)
    ensemble_ai = sum(w * v for w, v in zip(weights, values)) / total_w if total_w else 0.0
    ai_score = int(round(ensemble_ai * 100))

    # Perplexity numeric value (keep original output behavior)
    ppl_score = 0
    if ppl_model and (text or "").strip():
        try:
            encodings = ppl_tokenizer((text or "")[:2000], return_tensors="pt", truncation=True, max_length=512)
            with torch.no_grad():
                loss = ppl_model(**encodings, labels=encodings["input_ids"]).loss
                ppl_score = round(torch.exp(loss).item(), 2)
        except Exception:
            ppl_score = 0

    # AI examples (adaptive)
    ai_examples = []
    if heatmap_data:
        need = _example_count_from_ai_probability(ai_score)
        top_chunks = sorted(heatmap_data, key=lambda x: x.get("ai_score", 0), reverse=True)[:5]
        for item in top_chunks:
            for sent in _split_into_candidate_sentences(item.get("text", "")):
                ai_examples.append({"sentence": sent, "ai_score": int(item.get("ai_score", 0) or 0)})
                if len(ai_examples) >= need:
                    break
            if len(ai_examples) >= need:
                break

    # 4) Plagiarism (unchanged)
    sentences = [s.strip() for s in re.split(r"[.!?]", (text or "")) if len(s.split()) >= 20]
    sentences.sort(key=len, reverse=True)

    sample_size = min(4, len(sentences))
    samples = sentences[:sample_size]

    hits = 0
    matched_sources = []

    if samples:
        try:
            ddgs = DDGS()
            for sentence in samples:
                query = f'"{sentence[:100]}"'
                results = list(ddgs.text(query, max_results=1))
                if results:
                    hits += 1
                    matched_sources.append({
                        "sentence": sentence,
                        "url": results[0].get("href", "#"),
                        "title": results[0].get("title", "Found Match"),
                    })
        except Exception as e:
            print(f"DDG Search error: {e}")

    plag_score = int(round((hits / sample_size) * 100)) if sample_size > 0 else 0

    out = {
        "ai_probability_percent": ai_score,
        "ai_probability_sources": {
            "roberta": None if roberta_ai is None else round(roberta_ai * 100, 1),
            "perplexity_proxy": round(ppl_ai * 100, 1),
            "stylometry": round(style_ai * 100, 1),
        },
        "heatmap_chunks": heatmap_data,
        "perplexity": ppl_score,
        "plagiarism_percent": plag_score,
        "plagiarism_sources": matched_sources,
    }

    if ai_examples:
        out["ai_examples"] = ai_examples

    return out