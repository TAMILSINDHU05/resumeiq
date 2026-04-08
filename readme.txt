# 📄 ResumeIQ — Complete Setup Guide
# Automated Resume Evaluation & Ranking System using NLP

==============================================================
## HOW THE WHOLE SYSTEM WORKS (Simple Explanation)
==============================================================

  Browser (HTML + JS)
       │  ← you drag & drop resume files here
       │  ← you paste a job description here
       │  ← you click "Analyze"
       │
       │  FormData (files + JD text) ──POST──▶
       │
  Flask Backend (app.py)
       │  ← receives the files
       │  ← extracts text from PDF/DOCX
       │  ← runs NLP scoring
       │  ← returns ranked JSON
       │
       │  JSON results ◀──────────────────────
       │
  Browser renders ranked candidate cards


==============================================================
## STEP-BY-STEP SETUP
==============================================================

### 1. Make sure Python 3.10+ is installed
    python --version     (should say 3.10 or higher)

### 2. Create a virtual environment (keeps packages tidy)
    python -m venv venv

    # Activate it:
    # On Windows:
    venv\Scripts\activate
    # On Mac/Linux:
    source venv/bin/activate

### 3. Install required packages
    pip install -r requirements.txt

    This installs:
      flask         → web server framework
      flask-cors    → allows browser to call the API
      pdfplumber    → reads text from PDF files
      python-docx   → reads text from .docx files
      scikit-learn  → TF-IDF + cosine similarity math

### 4. Start the backend
    python app.py

    You should see:
      ============================================================
        ResumeIQ Backend — NLP Resume Evaluation Engine
      ============================================================
        scikit-learn TF-IDF : ✅ Ready
        PDF parsing         : ✅ Ready
        DOCX parsing        : ✅ Ready
        Server starting at  : http://localhost:5000
      ============================================================

### 5. Open the frontend
    Open static/index.html in your browser.
    (Or double-click the file — it works without a web server)

    The green dot at the top means it connected to the backend.

### 6. Use the app!
    - Upload 1-10 resumes (PDF, DOCX, or TXT)
    - Paste or quick-fill a job description
    - Click "Analyze & Rank Candidates"
    - See ranked results with scores!


==============================================================
## FOLDER STRUCTURE
==============================================================

resumeiq/
│
├── app.py              ← 🧠 The backend (NLP engine lives here)
├── requirements.txt    ← 📦 Python packages to install
├── uploads/            ← 📁 Temp folder for file processing
│                           (files are deleted after scoring)
│
└── static/
    └── index.html      ← 🖥  The frontend (open in browser)


==============================================================
## HOW THE NLP SCORING WORKS (Simple Terms)
==============================================================

When you upload a resume + job description, the backend does:

  STEP 1: Text Extraction
  ───────────────────────
  PDF  → pdfplumber opens each page and copies the text
  DOCX → python-docx reads each paragraph
  TXT  → just reads the file directly

  STEP 2: Cleaning the Text
  ─────────────────────────
  "Experienced in React.js, Node.js, and REST APIs!"
  → lowercase, remove punctuation, remove common words
  → ["experienced", "react.js", "node.js", "rest", "apis"]
  Also creates bigrams: ["react.js node.js", "node.js rest"]
  → This way "machine learning" counts as ONE skill

  STEP 3: TF-IDF Vectorization (50% of score)
  ────────────────────────────────────────────
  Converts text into a list of numbers (a "vector")
  Each number = how important that word is to THIS document

  Word importance = how often it appears in the resume
                    × how rare it is across all documents
  (Common words like "the" get low score; "TensorFlow" gets high)

  Then: cosine_similarity(jd_vector, resume_vector)
  → 1.0 = identical, 0.0 = completely different
  × 100 = score out of 100

  STEP 4: Skill Group Matching (30% of score)
  ────────────────────────────────────────────
  Groups related words so synonyms count:
    "javascript group": js, typescript, ts, node, nodejs...
    "python group": py, django, flask, pandas, numpy...

  If JD requires the "react" group and resume has "ReactJS"
  → still matches! (synonym coverage)

  STEP 5: Keyword Match % (10% of score)
  ───────────────────────────────────────
  Simple: "what % of JD keywords appear in the resume?"
  Also shows you WHICH keywords matched and which are missing

  STEP 6: Bonus Points
  ─────────────────────
  Years of experience: up to +8 pts
  Education level:     PhD=+15, Master's=+10, Bachelor's=+5

  FINAL SCORE:
  ────────────
  (TF-IDF × 0.50) + (Skill Groups × 0.30) + (Keywords × 0.10)
    + experience bonus + education bonus
  → clamped between 1 and 100


==============================================================
## TROUBLESHOOTING
==============================================================

  ❌ "Cannot reach backend"
  → Make sure you ran: python app.py
  → Check it shows "Server starting at http://localhost:5000"

  ❌ "could not extract text (possibly scanned/image PDF)"
  → The PDF is a scanned image, not a real PDF
  → Use a PDF with actual text (copy-pasteable text)
  → Or convert to TXT and upload that

  ❌ ModuleNotFoundError: No module named 'pdfplumber'
  → Run: pip install -r requirements.txt
  → Make sure your virtual environment is activated

  ❌ CORS error in browser console
  → Flask-CORS is installed and enabled in app.py
  → Try restarting the backend: Ctrl+C then python app.py


==============================================================
## MAKING IT BETTER (What You Can Add Next)
==============================================================

  1. Real OCR for scanned PDFs  → add pytesseract
  2. spaCy Named Entity Recognition → extract names/skills better
  3. Database storage           → save results to SQLite/PostgreSQL
  4. Export to Excel/CSV        → add openpyxl or pandas
  5. Email candidates           → add smtplib
  6. Deploy to the web          → use Render.com or Railway.app (free)
  7. Better scoring             → train a custom ML model on real data
