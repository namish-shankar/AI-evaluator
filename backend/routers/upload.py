from fastapi import APIRouter, UploadFile, File
import fitz
from services.llm_service import evaluate_document_with_ai
from services.detection import analyze_text_authenticity
from services.metrics import calculate_dynamic_trust_score, get_readability_and_tone
from services.verifier import verify_document_claims

router = APIRouter()

# This is now accessible via POST /api/upload
@router.post("/api/upload")
async def evaluate_document(file: UploadFile = File(...)):
    try:
        file_bytes = await file.read()
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        text = "".join([page.get_text() for page in doc])
        
        if not text.strip():
            return {"status": "error", "message": "Empty PDF"}

        # 1. Core LLM Extraction
        analysis = evaluate_document_with_ai(text)
        
        # 2. AI & Plagiarism
        auth = analyze_text_authenticity(text)
        
        # 3. Readability Metrics
        read = get_readability_and_tone(text)
        
        # 4. Verifier
        verification_results = verify_document_claims(text)
        
        # 5. Dynamic Rubric
        trust_metrics = {
            "originality": (100 - auth.get('plagiarism_percent', 0)) / 10.0,
            "authorship": (100 - auth.get('ai_probability_percent', 0)) / 10.0,
            "perplexity": min(auth.get('perplexity', 0) / 10.0, 10.0) if auth.get('perplexity') else 5.0,
            "fact_accuracy": 9.0 if len(verification_results) > 0 else 5.0,
            "structural_flow": min(read.get('reading_ease', 50) / 10.0, 10.0),
            "citation_density": 8.0 
        }
        
        rubric = calculate_dynamic_trust_score(trust_metrics)
        
        # Restructure the response to match frontend expectations
        return {
            "evaluation": analysis,
            "authenticity": auth,
            "verification": verification_results,
            "rubric": rubric,
            "readability": read,
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}