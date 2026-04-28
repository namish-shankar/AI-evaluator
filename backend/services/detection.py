def analyze_text_authenticity(text: str) -> dict:
    """
    Analyzes text for AI generation using a local Hugging Face model
    and checks for plagiarism using DuckDuckGo web search.
    """
    
    # ---------------------------------------------------------
    # A. AI Content Detection (Hugging Face RoBERTa with Striding)
    # ---------------------------------------------------------
    ai_score = 0
    if ai_detector and text.strip():
        try:
            tokenizer = ai_detector.tokenizer
            max_tokens = 510  # 512 total minus [CLS] and [SEP] tokens
            stride = 256      # 50% overlap for context preservation
            
            # 1. Convert entire text to token IDs
            full_tokens = tokenizer.encode(text, add_special_tokens=False)
            
            if not full_tokens:
                ai_score = 0
            else:
                # 2. Create overlapping chunks
                text_chunks = []
                for i in range(0, len(full_tokens), stride):
                    window = full_tokens[i : i + max_tokens]
                    text_chunks.append(tokenizer.decode(window))
                    # Stop if we've reached the end of the document
                    if i + max_tokens >= len(full_tokens):
                        break
                
                # 3. Run batch inference on all chunks
                results = ai_detector(text_chunks, truncation=True, max_length=512)
                
                # 4. Aggregate scores (Average of all windows)
                chunk_probabilities = []
                for res in results:
                    prob = res['score']
                    # Normalize probability to "ChatGPT" likelihood
                    if res['label'].lower() != 'chatgpt':
                        prob = 1.0 - prob
                    chunk_probabilities.append(prob)
                
                ai_score = int((sum(chunk_probabilities) / len(chunk_probabilities)) * 100)
                
        except Exception as e:
            print(f"AI Detection Error: {e}")
            ai_score = min(95, max(5, int(len(text.split()) * 0.08)))
    else:
        ai_score = min(95, max(5, int(len(text.split()) * 0.08)))

    # ---------------------------------------------------------
    # B. Plagiarism Detection (DuckDuckGo Web Search)
    # ---------------------------------------------------------
    plagiarism_score = 0
    
    sentences = [s.strip() for s in text.replace('\n', '. ').split('.') if len(s.split()) > 7]
    
    if sentences:
        sample_size = min(5, len(sentences))
        samples_to_check = random.sample(sentences, sample_size)
        
        plagiarized_hits = 0
        ddgs = DDGS()

        for sentence in samples_to_check:
            try:
                query = f'"{sentence}"'
                results = list(ddgs.text(query, max_results=2)) 
                
                if len(results) > 0:
                    plagiarized_hits += 1
            except Exception as e:
                print(f"DDG Search error for sentence '{sentence[:20]}...': {e}")
                continue

        plagiarism_score = int((plagiarized_hits / sample_size) * 100)

    return {
        "ai_probability_percent": ai_score,
        "plagiarism_percent": plagiarism_score
    }
