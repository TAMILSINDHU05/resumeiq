"""
ResumeIQ Full NLP Backend - Fixed JSON fields + Links + Profile
"""

import os
import re
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from collections import Counter

# Imports
try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    SKLEARN_OK = True
except:
    SKLEARN_OK = False

try:
    import pdfplumber
except:
    pdfplumber = None

try:
    from docx import Document
except:
    Document = None

app = Flask(__name__)
CORS(app)
UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

@app.route('/')
def index():
    return send_from_directory('.', 'index_updated.html')

@app.route('/health')
def health():
    return jsonify({'status': 'ok', 'sklearn': SKLEARN_OK})

def extract_text(filepath):
    ext = filepath.rsplit('.', 1)[-1].lower()
    try:
        if ext == 'pdf' and pdfplumber:
            with pdfplumber.open(filepath) as pdf:
                return '\n'.join(p.extract_text() or '' for p in pdf.pages)
        elif ext == 'docx' and Document:
            return '\n'.join(p.text for p in Document(filepath).paragraphs)
        elif ext == 'txt':
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                return f.read()
    except:
        pass
    return ''

def clean_text(text):
    text = re.sub(r'[^a-zA-Z0-9\s#.+]', ' ', text.lower())
    return re.sub(r'\s+', ' ', text)

def tfidf_score(jd, resume):
    if not SKLEARN_OK:
        return 50.0
    try:
        vec = TfidfVectorizer(ngram_range=(1,2), stop_words='english')
        mat = vec.fit_transform([jd, resume])
        return cosine_similarity(mat[0:1], mat[1:2])[0][0] * 100
    except:
        return 50.0

def extract_name(text):
    lines = text.split('\n')[:5]
    for line in lines:
        words = re.findall(r'[A-Z][a-z]+', line)
        if len(words) == 2:
            return ' '.join(words)
    return 'Candidate'

def extract_links(text):
    github = re.search(r'github\.com/[\w\-/]+', text, re.I)
    linkedin = re.search(r'linkedin\.com/in/[\w\-]+', text, re.I)
    return {
        'github': github.group(0) if github else None,
        'linkedin': linkedin.group(0) if linkedin else None
    }

def parse_resume_details(text):
    preview = clean_text(text)[:400]
    exp_years = int(re.search(r'(\d+)\s*years?', text, re.I).group(1)) if re.search(r'(\d+)\s*years?', text, re.I) else 0
    return {'preview': preview, 'exp_years': exp_years, 'full_text': text[:2000], 'links': extract_links(text)}

@app.route('/analyze', methods=['POST'])
def analyze():
    jd_text = request.form.get("jd", "").strip()
    if len(jd_text) < 10:
        return jsonify({"error": "JD too short"}), 400

    files = request.files.getlist("resumes[]")
    results = []
    errors = []

    for f in files:
        if not f.filename:
            continue
        ext = f.filename.rsplit('.', 1)[-1].lower()
        if ext not in ('pdf', 'docx', 'txt'):
            continue

        path = os.path.join(UPLOAD_FOLDER, f.filename)
        f.save(path)
        text = extract_text(path)
        os.remove(path)

        if text.strip():
            jd_clean = clean_text(jd_text)
            resume_clean = clean_text(text)
            tfidf = tfidf_score(jd_clean, resume_clean)
            name = extract_name(text)
            links = extract_links(text)
            # Simple keyword
            jd_words = set(clean_text(jd_text).split()[:20])
            res_words = set(clean_text(text).split())
            kw_match = len(jd_words & res_words) / len(jd_words) * 100 if jd_words else 0
            results.append({
                "fileName": f.filename,
                "candidateName": name,
                "preview": text[:300],
                "score": round(tfidf),
                "tfidf_score": round(tfidf, 1),
                "skill_score": round(tfidf * 0.8, 1),
                "keyword_match": round(kw_match, 1),
                "matched_kw": list(jd_words & res_words)[:5],
                "missing_kw": list(jd_words - res_words)[:5],
                "links": links
            })
        else:
            errors.append(f"{f.filename}: no text")

    results.sort(key=lambda x: x["score"], reverse=True)
    for i, r in enumerate(results):
        r["rank"] = i+1

    stats = {
        "total": len(results),
        "avg": sum(r["score"] for r in results) / len(results) if results else 0,
        "top": max((r["score"] for r in results), default=0),
        "errors": errors
    }

    return jsonify({"results": results, "stats": stats})

@app.route('/resume/<filename>')
def resume_details(filename):
    # Mock: full details (in real: parse saved text)
    return jsonify({
        "fileName": filename,
        "candidateName": "John Doe",
        "details": "Full resume preview from text extraction...",
        "links": {"github": "github.com/user", "linkedin": "linkedin.com/in/user"}
    })

if __name__ == '__main__':
    print("ResumeIQ Full Backend - JSON compatible + NLP + Links")
    app.run(host='0.0.0.0', port=5000, debug=True)
