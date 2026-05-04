from pydantic import BaseModel, Field
from fastapi import APIRouter, HTTPException, UploadFile, File
import fitz
from services.llm_service import evaluate_document_with_ai
from services.detection import analyze_text_authenticity
from services.verifier import verify_document_claims, verify_single_claim
from services.metrics import calculate_dynamic_trust_score, get_readability_and_tone

router = APIRouter(prefix="/api", tags=["evaluation"])


class EvaluateTextRequest(BaseModel):
	text: str = Field(..., min_length=50, description="Raw report/document text")


class VerifyClaimsRequest(BaseModel):
	claims: list[str] = Field(..., min_length=1, max_length=15)
	search_context: str = Field(default="")


def _build_trust_metrics(authenticity: dict, readability: dict, verification_results: list) -> dict:
	"""Map raw signals to the 0-10 rubric inputs expected by calculate_dynamic_trust_score."""
	auth = authenticity or {}
	read = readability or {}
	verification_results = verification_results or []

	return {
		"originality": (100 - float(auth.get("plagiarism_percent", 0))) / 10.0,
		"authorship": (100 - float(auth.get("ai_probability_percent", 0))) / 10.0,
		"perplexity": min(float(auth.get("perplexity", 0)) / 10.0, 10.0) if auth.get("perplexity") else 5.0,
		"fact_accuracy": 9.0 if len(verification_results) > 0 else 5.0,
		"structural_flow": min(float(read.get("reading_ease", 50)) / 10.0, 10.0),
		# citation_density deprecated; keep as None to exclude from scoring
		"citation_density": None,
	}


@router.post("/evaluate")
async def evaluate_pdf(file: UploadFile = File(...)):
	"""Primary entrypoint: upload PDF and get evaluation+authenticity+verification."""
	try:
		file_bytes = await file.read()
		doc = fitz.open(stream=file_bytes, filetype="pdf")
		text = "".join([page.get_text() for page in doc])
		if not text.strip():
			raise HTTPException(status_code=400, detail="Empty PDF")

		ai_results = evaluate_document_with_ai(text)
		authenticity = analyze_text_authenticity(text)
		verification = verify_document_claims(text)
		readability = get_readability_and_tone(text)

		trust_metrics = _build_trust_metrics(authenticity, readability, verification)
		trust_index = calculate_dynamic_trust_score(trust_metrics)

		return {
			"status": "success",
			"evaluation": ai_results,
			"authenticity": authenticity,
			"verification": verification,
			"trust_index": trust_index,
		}
	except HTTPException:
		raise
	except Exception as e:
		raise HTTPException(status_code=500, detail=f"Evaluation failed: {str(e)}")


@router.post("/evaluate-text")
def evaluate_text(payload: EvaluateTextRequest):
	try:
		ai_results = evaluate_document_with_ai(payload.text)
		authenticity = analyze_text_authenticity(payload.text)
		verification = verify_document_claims(payload.text)
		readability = get_readability_and_tone(payload.text)

		trust_metrics = _build_trust_metrics(authenticity, readability, verification)
		trust_index = calculate_dynamic_trust_score(trust_metrics)

		return {
			"status": "success",
			"evaluation": ai_results,
			"authenticity": authenticity,
			"verification": verification,
			"trust_index": trust_index,
		}
	except Exception as e:
		raise HTTPException(status_code=500, detail=f"Evaluation failed: {str(e)}")


@router.post("/verify-claims")
def verify_claims(payload: VerifyClaimsRequest):
	try:
		results = [verify_single_claim(claim, payload.search_context) for claim in payload.claims]
		return {
			"status": "success",
			"count": len(results),
			"results": results,
		}
	except Exception as e:
		raise HTTPException(status_code=500, detail=f"Claim verification failed: {str(e)}")
