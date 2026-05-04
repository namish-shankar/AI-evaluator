import json
import google.genai as genai
from google.genai import types
from utils.config import get_gemini_api_key
import re

try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS

try:
    from sentence_transformers import CrossEncoder
except Exception:
    CrossEncoder = None

MODEL_CANDIDATES = [
    # Keep a broad set; availability depends on project/quota/region.
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
    "gemini-1.5-flash",
    "gemini-1.5-pro",
]

# Lazy-loaded local verifier (keyless)
_LOCAL_NLI = None

def _get_local_nli():
    global _LOCAL_NLI
    if _LOCAL_NLI is not None:
        return _LOCAL_NLI
    if CrossEncoder is None:
        _LOCAL_NLI = None
        return None

    # DeBERTa MNLI cross-encoder (free). Strong for entailment classification.
    # NOTE: first run downloads model weights.
    _LOCAL_NLI = CrossEncoder("cross-encoder/nli-deberta-v3-base")
    return _LOCAL_NLI


def _fallback_claim_result(claim: str) -> dict:
    return {
        "claim": claim,
        "status": "Unverified",
        "reason": "Automated verification unavailable.",
        "source_context": "",
    }


def _normalize_status(value: str) -> str:
    val = (value or "").strip().lower()
    if val == "verified":
        return "Verified"
    if val == "contradicted":
        return "Contradicted"
    return "Unverified"


def _humanize_gemini_error(e: Exception) -> str:
    msg = str(e)
    if "RESOURCE_EXHAUSTED" in msg or "429" in msg or "quota" in msg.lower():
        return (
            "Gemini quota/rate-limit exhausted for this API key/project. "
            "Enable billing / raise quota or use keyless verification fallback."
        )
    if "401" in msg or "403" in msg or "API key" in msg.lower():
        return (
            "Gemini authentication/permission error. Check key restrictions and that Gemini API is enabled."
        )
    return f"Gemini request failed: {msg}"


def _looks_like_soft_fact(sentence: str) -> bool:
    s = (sentence or "").strip()
    if not s:
        return True

    if re.search(r"\b(19\d{2}|20\d{2})\b", s):
        return True

    cap_tokens = re.findall(r"\b[A-Z][a-z]+\b", s)
    if len(cap_tokens) >= 3:
        return True

    if re.search(r"\b(founded|born|died|located in|headquartered|acquired|launched in)\b", s, flags=re.I):
        return True

    return False


def _looks_like_technical_claim(sentence: str) -> bool:
    s = (sentence or "").strip()
    if len(s.split()) < 8:
        return False

    tech_kw = r"(model|algorithm|architecture|pipeline|dataset|benchmark|parameter|latency|throughput|accuracy|f1|precision|recall|auc|mcc|bleu|rouge|gpu|cpu|tpu|memory|batch|epochs?|optimizer)"
    has_kw = bool(re.search(tech_kw, s, flags=re.I))
    has_num = bool(re.search(r"\b\d+(?:\.\d+)?\b|%", s))

    if _looks_like_soft_fact(s):
        return False

    return has_kw or has_num


def _fallback_claim_extraction(text: str) -> list[str]:
    raw = re.split(r"[.!?]\s+", (text or "").replace("\n", " "))
    candidates = [s.strip() for s in raw if _looks_like_technical_claim(s)]
    return candidates[:5]


def _ddg_evidence_for_claim(claim: str, max_results: int = 3) -> list[dict]:
    evidence = []
    try:
        ddgs = DDGS()
        results = list(ddgs.text(claim, max_results=max_results))
        for r in results:
            evidence.append(
                {
                    "title": r.get("title") or "",
                    "url": r.get("href") or r.get("url") or "",
                    "snippet": r.get("body") or r.get("snippet") or "",
                }
            )
    except Exception as e:
        print(f"DDG evidence error: {e}")
    return [e for e in evidence if (e.get("snippet") or "").strip()]


def _local_verify_with_evidence(claim: str) -> dict:
    nli = _get_local_nli()
    if nli is None:
        return {
            "claim": claim,
            "status": "Unverified",
            "reason": "",
            "source_context": "",
        }

    evidence = _ddg_evidence_for_claim(claim, max_results=3)
    if not evidence:
        return {
            "claim": claim,
            "status": "Unverified",
            "reason": "",
            "source_context": "",
        }

    # Score entailment per snippet
    pairs = [[e["snippet"], claim] for e in evidence]
    scores = nli.predict(pairs)

    # CrossEncoder returns logits for labels depending on model; for this model,
    # it's typically a 3-class NLI output. sentence-transformers CrossEncoder
    # returns an array-like of shape (N, 3).
    best = None
    for ev, sc in zip(evidence, scores):
        try:
            # label order is [contradiction, entailment, neutral] for many MNLI heads
            contradiction = float(sc[0])
            entailment = float(sc[1])
            neutral = float(sc[2])
        except Exception:
            continue

        item = {
            "ev": ev,
            "contradiction": contradiction,
            "entailment": entailment,
            "neutral": neutral,
        }
        if best is None or item["entailment"] > best["entailment"]:
            best = item

    if best is None:
        return {
            "claim": claim,
            "status": "Unverified",
            "reason": "Unable to score evidence for this claim.",
            "source_context": "",
        }

    # Decide label with margin
    ent = best["entailment"]
    con = best["contradiction"]

    if ent - con > 1.0:
        status = "Verified"
    elif con - ent > 1.0:
        status = "Contradicted"
    else:
        status = "Unverified"

    ev = best["ev"]
    src = "\n".join(
        [
            f"{ev.get('title','').strip()}".strip(),
            f"{ev.get('url','').strip()}".strip(),
            f"{ev.get('snippet','').strip()}".strip(),
        ]
    ).strip()

    return {
        "claim": claim,
        "status": status,
        "reason": "",
        "source_context": src,
    }


def verify_single_claim(claim: str, search_context: str = "") -> dict:
    api_key = get_gemini_api_key()

    # Prefer Gemini if available, otherwise use keyless fallback.
    if api_key:
        client = genai.Client(api_key=api_key)

        prompt = f"""
You are a technical fact-checker.
Given the claim, classify as one of: Verified, Contradicted, Unverified.
Return STRICT JSON only: {{"status": "Verified|Contradicted|Unverified", "reason": "..."}}

Claim: {claim}

Context (may be empty): {search_context}
"""

        try:
            response = None
            last_error = None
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
                except Exception as e:
                    last_error = e
                    continue

            if response is None:
                raise RuntimeError(_humanize_gemini_error(last_error or RuntimeError("No model attempted")))

            parsed = json.loads(response.text)
            if not isinstance(parsed, dict):
                parsed = {}

            return {
                "claim": claim,
                "status": _normalize_status(parsed.get("status", "Unverified")),
                "reason": (parsed.get("reason") or "No conclusive evidence was provided to automatically verify this technical claim.").strip(),
                "source_context": search_context if search_context else "",
            }
        except Exception as e:
            # Fall back to keyless verification if Gemini fails.
            print(f"Gemini verify failed, falling back: {e}")
            keyless = _local_verify_with_evidence(claim)
            # Keep user-facing output clean.
            keyless["reason"] = ""
            return keyless

    return _local_verify_with_evidence(claim)


def verify_document_claims(text: str) -> list:
    api_key = get_gemini_api_key()

    # Claim extraction: try Gemini if available, otherwise heuristic extraction.
    claims = []
    if api_key:
        client = genai.Client(api_key=api_key)
        extract_prompt = f"""
You are a Technical Auditor.

Task: extract ONLY verifiable ENGINEERING/SCIENTIFIC claims.

STRICT EXCLUSIONS (do NOT output these):
- Names of people, organization names, locations, dates/years, historical events

INCLUDE ONLY:
- Architectural/system design claims
- Algorithmic/model choices
- Performance metrics
- Hardware specs
- Logic flows / pipeline steps

Return ONLY a JSON array of strings.
If no technical claims exist, return []

Text:
{text[:12000]}
"""

        try:
            response = None
            for model_name in MODEL_CANDIDATES:
                try:
                    response = client.models.generate_content(
                        model=model_name,
                        contents=extract_prompt,
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                        ),
                    )
                    break
                except Exception:
                    continue

            if response is not None:
                parsed = json.loads(response.text)
                if isinstance(parsed, dict):
                    parsed = parsed.get(list(parsed.keys())[0], [])
                if isinstance(parsed, list):
                    claims = [c for c in parsed if isinstance(c, str) and _looks_like_technical_claim(c)]
                    claims = claims[:5]
        except Exception as e:
            print(f"Gemini extraction failed: {e}")
            claims = []

    if not claims:
        claims = _fallback_claim_extraction(text)

    if not claims:
        return []

    return [verify_single_claim(c, search_context="") for c in claims]