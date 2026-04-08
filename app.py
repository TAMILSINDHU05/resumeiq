"""
╔══════════════════════════════════════════════════════════════╗
║       ResumeIQ — NLP-Powered Resume Evaluation Backend       ║
║                                                              ║
║  HOW IT WORKS (simple explanation):                          ║
║  1. You upload PDFs/DOCXs → we extract raw text              ║
║  2. We tokenize + clean both resume & job description        ║
║  3. TF-IDF scores how "important" each word is               ║
║  4. Cosine similarity measures how "close" two texts are     ║
║  5. We add bonus points for skills/experience                ║
║  6. Results sorted → sent back to your browser as JSON       ║
╚══════════════════════════════════════════════════════════════╝
"""

import os
import re
import json
import math
import logging
from collections import Counter
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

# ─── PDF / DOCX parsing ───────────────────────────────────────
try:
    import pdfplumber          # extracts text from PDF files
except ImportError:
    pdfplumber = None

try:
    from docx import Document  # extracts text from .docx files
except ImportError:
    Document = None

try:
    import pytesseract         # OCR for scanned/image PDFs
    from pytesseract import TesseractNotFoundError
    from PIL import Image, ImageFilter
    TESSERACT_AVAILABLE = False

    # If Tesseract is installed outside PATH, explicitly set common Windows locations.
    for candidate in [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"
    ]:
        if os.path.exists(candidate):
            pytesseract.pytesseract.tesseract_cmd = candidate
            break

    try:
        pytesseract.get_tesseract_version()
        TESSERACT_AVAILABLE = True
    except TesseractNotFoundError:
        log.warning("Tesseract executable not found for pytesseract OCR.")
        TESSERACT_AVAILABLE = False
except ImportError:
    pytesseract = None
    Image = None
    TESSERACT_AVAILABLE = False

# ─── scikit-learn TF-IDF ─────────────────────────────────────
try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    SKLEARN_OK = True
except ImportError:
    SKLEARN_OK = False

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("ResumeIQ")

app = Flask(__name__)
CORS(app)   # allow the frontend HTML file to call this API

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB limit per file


@app.route("/")
def index():
    return send_from_directory('.', "index_updated.html")


@app.after_request
def add_no_cache_headers(response):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


# ══════════════════════════════════════════════════════════════
#  STEP 1 — TEXT EXTRACTION
#  "Read the resume file and get plain text out of it"
# ══════════════════════════════════════════════════════════════

def extract_text_from_pdf(filepath: str) -> str:
    """
    pdfplumber opens the PDF page by page and grabs all text.
    If the PDF is scanned or image-based, fall back to OCR with pytesseract.
    """
    if pdfplumber is None:
        return ""

    text_parts = []
    ocr_parts  = []
    try:
        with pdfplumber.open(filepath) as pdf:
            for idx, page in enumerate(pdf.pages, start=1):
                t = page.extract_text()
                if t and t.strip():
                    text_parts.append(t)
                    continue

                if pytesseract is not None and TESSERACT_AVAILABLE:
                    try:
                        img = page.to_image(resolution=300).original
                        if img is None:
                            log.warning(f"Could not render page {idx} to image for OCR.")
                            continue

                        if hasattr(img, "convert"):
                            ocr_img = img.convert("RGB")
                        else:
                            ocr_img = img

                        # enhance for OCR
                        ocr_img = ocr_img.convert("L")
                        ocr_img = ocr_img.resize((ocr_img.width * 2, ocr_img.height * 2), Image.LANCZOS)
                        ocr_img = ocr_img.filter(ImageFilter.MedianFilter(size=3))
                        ocr_img = ocr_img.point(lambda x: 0 if x < 140 else 255, "1")

                        ocr_configs = ["--oem 3 --psm 3", "--oem 3 --psm 6", "--oem 3 --psm 1"]
                        ocr_text = ""
                        for cfg in ocr_configs:
                            ocr_text = pytesseract.image_to_string(ocr_img, lang="eng", config=cfg)
                            if ocr_text and ocr_text.strip():
                                break

                        if ocr_text and ocr_text.strip():
                            ocr_parts.append(ocr_text)
                        else:
                            log.warning(f"OCR returned empty text for page {idx}.")
                    except Exception as ocr_err:
                        log.warning(f"OCR error on PDF page {idx}: {ocr_err}")
                else:
                    log.warning(f"No OCR available or no text found for page {idx}.")
    except Exception as e:
        log.warning(f"PDF parse error: {e}")

    if text_parts:
        return "\n".join(text_parts)
    if ocr_parts:
        return "\n".join(ocr_parts)
    return ""


def extract_text_from_docx(filepath: str) -> str:
    """
    python-docx reads each paragraph in the Word document.
    Like opening a .docx and reading it line by line.
    """
    if Document is None:
        return ""
    try:
        doc = Document(filepath)
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    except Exception as e:
        log.warning(f"DOCX parse error: {e}")
        return ""


def extract_text_from_txt(filepath: str) -> str:
    """Plain .txt — just read it directly."""
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
    except Exception:
        return ""


def extract_text(filepath: str) -> str:
    """Router: pick the right extractor based on file extension."""
    ext = filepath.rsplit(".", 1)[-1].lower()
    if ext == "pdf":
        return extract_text_from_pdf(filepath)
    elif ext == "docx":
        return extract_text_from_docx(filepath)
    elif ext == "txt":
        return extract_text_from_txt(filepath)
    return ""


# ══════════════════════════════════════════════════════════════
#  STEP 2 — TEXT CLEANING & TOKENIZATION
#  "Break the messy text into clean individual words"
# ══════════════════════════════════════════════════════════════

# Common words that add no meaning ("the", "a", "is", etc.)
STOPWORDS = {
    "the","a","an","and","or","but","in","on","at","to","for","of","with",
    "is","was","are","were","be","been","have","has","had","do","does","did",
    "will","would","could","should","may","might","shall","can","not","no",
    "by","from","as","this","that","it","its","we","our","us","you","your",
    "he","she","they","their","i","my","me","am","if","then","so","up","out",
    "also","than","more","very","just","about","like","such","well","per",
}

def clean_tokens(text: str) -> list[str]:
    """
    1. Lowercase everything
    2. Keep only letters, numbers, +, #, .
    3. Split by whitespace
    4. Remove stopwords and very short words
    
    Example:
      "Experienced in React.js and Node.js!" 
      → ["experienced", "react.js", "node.js"]
    """
    text = text.lower()
    text = re.sub(r"[^a-z0-9+#.\s]", " ", text)
    tokens = text.split()
    return [t for t in tokens if len(t) > 2 and t not in STOPWORDS]


def make_ngrams(tokens: list[str], n: int = 2) -> list[str]:
    """
    Bigrams: join consecutive word pairs so "machine learning"
    is treated as ONE skill, not two separate words.
    
    ["machine", "learning", "python"] 
    → ["machine learning", "learning python"]
    """
    return [" ".join(tokens[i:i+n]) for i in range(len(tokens) - n + 1)]


def get_features(text: str) -> list[str]:
    """Combine unigrams + bigrams for richer matching."""
    tokens = clean_tokens(text)
    return tokens + make_ngrams(tokens)


# ══════════════════════════════════════════════════════════════
#  STEP 3 — SKILL TAXONOMY
#  "Group related keywords so 'js' and 'javascript' count the same"
# ══════════════════════════════════════════════════════════════

SKILL_GROUPS: dict[str, list[str]] = {
    "javascript":  ["javascript","js","es6","ecmascript","node","nodejs","npm","typescript","ts","jsx","tsx"],
    "react":       ["react","reactjs","hooks","redux","nextjs","next.js","gatsby","zustand","context api"],
    "python":      ["python","py","django","flask","fastapi","pandas","numpy","scipy","scikit","tensorflow","pytorch","keras"],
    "data":        ["sql","mysql","postgresql","postgres","mongodb","redis","elasticsearch","tableau","power bi","etl","spark","hadoop"],
    "cloud":       ["aws","azure","gcp","cloud","docker","kubernetes","k8s","ci/cd","devops","terraform","linux","ansible","jenkins"],
    "design":      ["figma","sketch","adobe xd","ui","ux","css","sass","scss","tailwind","styled-components","bootstrap","responsive"],
    "soft_skills": ["agile","scrum","communication","leadership","teamwork","problem solving","analytical","mentoring","collaboration"],
    "ai_ml":       ["machine learning","deep learning","nlp","computer vision","llm","gpt","bert","transformers","ai","generative","rag"],
    "mobile":      ["react native","flutter","swift","kotlin","android","ios","mobile","expo","xcode"],
    "testing":     ["jest","cypress","selenium","unit test","integration test","tdd","bdd","qa","testing","pytest","mocha"],
    "backend":     ["rest api","graphql","microservices","grpc","websocket","oauth","jwt","api","express","fastapi","spring"],
    "database":    ["database","orm","prisma","sequelize","mongoose","sqlalchemy","migrations","indexing","normalization"],
}


def skill_group_score(resume_text: str, jd_text: str) -> tuple[float, list[str]]:
    """
    For each skill group (like 'react', 'python'):
      - Check if the JD mentions this skill group
      - If yes, check if the resume also mentions it
      - Score = matched groups / required groups
    
    This handles synonyms: if JD says "TypeScript" and resume
    says "TS", both map to the 'javascript' group → still matches!
    """
    jd_lower  = jd_text.lower()
    res_lower = resume_text.lower()
    required_groups = []
    matched_groups  = []

    for group, synonyms in SKILL_GROUPS.items():
        jd_has = any(s in jd_lower for s in synonyms)
        if not jd_has:
            continue
        required_groups.append(group)
        res_has = any(s in res_lower for s in synonyms)
        if res_has:
            matched_groups.append(group)

    score = (len(matched_groups) / len(required_groups) * 100) if required_groups else 50.0
    return score, matched_groups


# ══════════════════════════════════════════════════════════════
#  STEP 4 — TF-IDF COSINE SIMILARITY  (the core NLP magic)
#  
#  TF-IDF = Term Frequency × Inverse Document Frequency
#
#  TF  = how often word appears in THIS document
#  IDF = how rare the word is across ALL documents
#        (common words like "the" get low IDF → less weight)
#
#  Cosine Similarity = how "similar" two vectors (documents)
#  are in direction, not size. Range: 0.0 (no match) → 1.0 (identical)
# ══════════════════════════════════════════════════════════════

def tfidf_cosine_score(resume_text: str, jd_text: str) -> float:
    """
    1. TfidfVectorizer converts texts to numeric vectors
       "python developer" → [0, 0.7, 0, 0.5, ...]
    2. cosine_similarity measures the angle between vectors
       → returns a score between 0 and 1
    3. We multiply by 100 to get a percentage
    """
    if not SKLEARN_OK:
        return 50.0
    try:
        vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),   # use single words AND word pairs
            stop_words="english", # ignore common English words
            max_features=3000,    # keep only top 3000 unique terms
            sublinear_tf=True,    # dampen very frequent terms (log scale)
        )
        matrix = vectorizer.fit_transform([jd_text, resume_text])
        score  = cosine_similarity(matrix[0:1], matrix[1:2])[0][0]
        return float(score * 100)
    except Exception as e:
        log.warning(f"TF-IDF error: {e}")
        return 50.0


# ══════════════════════════════════════════════════════════════
#  STEP 5 — BONUS SIGNALS
#  "Extra points for years of experience, education, etc."
# ══════════════════════════════════════════════════════════════

def extract_experience_years(text: str) -> int:
    """
    Look for patterns like:
      "5 years of experience", "8+ years", "3 years experience"
    Returns the highest number found (candidate's total experience).
    """
    patterns = [
        r"(\d+)\+?\s*years?\s+(?:of\s+)?(?:experience|exp)",
        r"(\d+)\+?\s*yrs?\s+(?:of\s+)?(?:experience|exp)",
        r"experience\s+of\s+(\d+)\+?\s*years?",
    ]
    found = []
    for p in patterns:
        matches = re.findall(p, text.lower())
        found.extend(int(m) for m in matches)
    return max(found) if found else 0


def extract_education_level(text: str) -> int:
    """
    Assign education bonus points:
      PhD → 15, Master's → 10, Bachelor's → 5
    """
    t = text.lower()
    if any(x in t for x in ["phd", "ph.d", "doctorate", "doctor of"]):
        return 15
    if any(x in t for x in ["master", "msc", "m.sc", "mba", "m.tech", "ms "]):
        return 10
    if any(x in t for x in ["bachelor", "bsc", "b.sc", "b.tech", "be ", "b.e"]):
        return 5
    return 0


def extract_keyword_matches(resume_text: str, jd_text: str) -> tuple[list[str], list[str], float]:
    """
    Find which JD keywords ARE and ARE NOT in the resume.
    Returns: (matched_keywords, missing_keywords, match_percentage)
    """
    # Get top keywords from JD (by frequency, ignoring stopwords)
    jd_tokens = clean_tokens(jd_text)
    jd_counts = Counter(jd_tokens)
    # Take top 50 most relevant JD keywords
    top_jd_kw = [w for w, _ in jd_counts.most_common(50) if len(w) > 3]

    res_set = set(clean_tokens(resume_text))

    matched = [kw for kw in top_jd_kw if kw in res_set]
    missing = [kw for kw in top_jd_kw if kw not in res_set][:8]

    pct = (len(matched) / len(top_jd_kw) * 100) if top_jd_kw else 0
    return matched[:12], missing, round(pct, 1)


# ══════════════════════════════════════════════════════════════
#  STEP 6 — MASTER SCORING FUNCTION
#  "Combine all signals into one final score"
# ══════════════════════════════════════════════════════════════

def score_resume(resume_text: str, jd_text: str) -> dict:
    """
    Final score formula:
    ┌────────────────────────────────────────────────────┐
    │  50% × TF-IDF cosine similarity                    │
    │  30% × Skill group coverage                        │
    │  10% × Direct keyword match %                      │
    │  + up to 8 bonus pts for experience years          │
    │  + up to 5 bonus pts for education level           │
    └────────────────────────────────────────────────────┘
    Clamped between 1 and 100.
    """
    # Core NLP scores
    tfidf_score  = tfidf_cosine_score(resume_text, jd_text)
    skill_score, matched_groups = skill_group_score(resume_text, jd_text)
    matched_kw, missing_kw, kw_pct = extract_keyword_matches(resume_text, jd_text)

    # Bonus signals
    exp_years  = extract_experience_years(resume_text)
    edu_bonus  = extract_education_level(resume_text)
    exp_bonus  = min(exp_years * 1.0, 8)  # max 8 pts from experience

    # Weighted combination
    raw = (
        tfidf_score  * 0.50 +
        skill_score  * 0.30 +
        kw_pct       * 0.10 +
        exp_bonus          +
        edu_bonus
    )
    final_score = max(1, min(100, round(raw)))

    return {
        "score":          final_score,
        "tfidf_score":    round(tfidf_score,  1),
        "skill_score":    round(skill_score,  1),
        "keyword_match":  kw_pct,
        "matched_kw":     matched_kw,
        "missing_kw":     missing_kw,
        "matched_groups": matched_groups,
        "exp_years":      exp_years,
        "edu_bonus":      edu_bonus,
    }


# ══════════════════════════════════════════════════════════════
#  STEP 7 — CANDIDATE NAME EXTRACTION
#  "Try to figure out the person's name from their resume"
# ══════════════════════════════════════════════════════════════

def extract_candidate_name(text: str, filename: str) -> str:
    """
    Strategy:
    1. Look at the first 3 lines — names usually appear at the top
    2. Find a line with 2-4 capitalized words (like "John Smith")
    3. Fall back to the filename if no name found
    """
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    name_pattern = re.compile(r"^([A-Z][a-z]+ ){1,3}[A-Z][a-z]+$")
    for line in lines[:5]:
        if name_pattern.match(line.strip()):
            return line.strip()
    # Fallback: clean up filename
    base = os.path.splitext(os.path.basename(filename))[0]
    return re.sub(r"[_\-]", " ", base).title()


# ══════════════════════════════════════════════════════════════
#  STEP 8 — EMAIL EXTRACTION
# ══════════════════════════════════════════════════════════════

def extract_email(text: str) -> str:
    match = re.search(r"[\w.+\-]+@[\w\-]+\.[a-z]{2,}", text, re.IGNORECASE)
    return match.group(0) if match else ""


# ══════════════════════════════════════════════════════════════
#  API ROUTES
# ══════════════════════════════════════════════════════════════

@app.route("/health", methods=["GET"])
def health():
    """Quick check: is the server running?"""
    return jsonify({
        "status":      "ok",
        "sklearn":     SKLEARN_OK,
        "pdfplumber":  pdfplumber is not None,
        "docx":        Document is not None,
        "ocr":         pytesseract is not None,
        "tesseract":   getattr(pytesseract.pytesseract, 'tesseract_cmd', None) if pytesseract is not None else None,
    })


@app.route("/analyze", methods=["POST"])
def analyze():
    if "resumes[]" not in request.files:
        return jsonify({"results": [], "stats": {"total": 0, "avg": 0, "top": 0, "errors": ["No resume files uploaded"]}}), 200
    # rest unchanged
def analyze():
    """
    ┌─────────────────────────────────────────────────────────┐
    │  MAIN ENDPOINT                                          │
    │                                                         │
    │  Receives: multipart/form-data with                     │
    │    - resumes[]  : one or more resume files              │
    │    - jd         : job description text                  │
    │                                                         │
    │  Returns: JSON with ranked candidates list              │
    └─────────────────────────────────────────────────────────┘
    """
    # ── Validate inputs ──────────────────────────────────────
    if "resumes[]" not in request.files:
        return jsonify({"error": "No resume files uploaded."}), 400

    jd_text = request.form.get("jd", "").strip()
    if not jd_text:
        return jsonify({"error": "Job description is required."}), 400
    if len(jd_text) < 30:
        return jsonify({"error": "Job description is too short. Please provide more detail."}), 400

    files = request.files.getlist("resumes[]")
    if len(files) > 10:
        return jsonify({"error": "Maximum 10 resumes allowed per batch."}), 400

    # ── Process each resume ───────────────────────────────────
    results = []
    errors  = []

    for file in files:
        if not file.filename:
            continue

        # Security: only allow safe extensions
        ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
        if ext not in ("pdf", "docx", "txt"):
            errors.append(f"{file.filename}: unsupported format")
            continue

        # Save to disk temporarily
        safe_name = re.sub(r"[^a-zA-Z0-9_.\-]", "_", file.filename)
        save_path = os.path.join(UPLOAD_FOLDER, safe_name)
        file.save(save_path)

        # Extract text
        resume_text = extract_text(save_path)

        # Clean up temp file
        try:
            os.remove(save_path)
        except Exception:
            pass

        if not resume_text.strip():
            errors.append(f"{file.filename}: could not extract text (possibly scanned/image PDF)")
            continue

        # Run NLP scoring
        scoring = score_resume(resume_text, jd_text)

        # Extract meta info
        name  = extract_candidate_name(resume_text, file.filename)
        email = extract_email(resume_text)

        # Build preview (first 400 chars)
        preview = resume_text[:400].replace("\n", " ")
        preview = re.sub(r"\s+", " ", preview).strip()

        results.append({
            "fileName":       file.filename,
            "candidateName":  name,
            "email":          email,
            "preview":        preview,
            **scoring,
        })

    if not results and errors:
        return jsonify({"error": "All files failed: " + "; ".join(errors)}), 422

    # ── Rank by score ─────────────────────────────────────────
    results.sort(key=lambda r: r["score"], reverse=True)
    for i, r in enumerate(results):
        r["rank"] = i + 1

    # ── Compute summary statistics ────────────────────────────
    scores = [r["score"] for r in results]
    stats = {
        "total":    len(results),
        "avg":      round(sum(scores) / len(scores)) if scores else 0,
        "top":      max(scores) if scores else 0,
        "min":      min(scores) if scores else 0,
        "errors":   errors,
    }

    log.info(f"Analyzed {len(results)} resumes. Top score: {stats['top']}")
    return jsonify({"results": results, "stats": stats})


# ══════════════════════════════════════════════════════════════
#  RUN
# ══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("\n" + "="*60)
    print("  ResumeIQ Backend — NLP Resume Evaluation Engine")
    print("="*60)
    print(f"  scikit-learn TF-IDF : {'✅ Ready' if SKLEARN_OK else '❌ Not installed'}")
    print(f"  PDF parsing         : {'✅ Ready' if pdfplumber else '❌ Not installed'}")
    print(f"  DOCX parsing        : {'✅ Ready' if Document else '❌ Not installed'}")
    print(f"\n  Server starting at  : http://localhost:5001")
    print("="*60 + "\n")
app.run(debug=True, host="0.0.0.0", port=5000)
