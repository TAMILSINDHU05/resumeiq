# ResumeIQ - NLP Resume Matcher (FIXED!)

## 🎯 What it does
Upload PDF resumes + job description → AI ranks candidates by:
- **TF-IDF + Cosine Similarity** (text match)
- **Skill synonym matching** (React = reactjs)
- **Keyword coverage**
- **Experience years**
- **Education level**

## 🚀 Quick Start (Windows)

1. **Open terminal in project folder** (venv active)
```
venv\Scripts\activate
pip install -r requirements.txt
```

2. **Run backend** 
```
python app.py
```
✅ See `Server starting at http://localhost:5000`

3. **Open browser**
```
http://localhost:5000
```
Green dot = backend connected.

4. **Test**
- Drag PDF resume
- Paste JD or use quick-fill
- Click Analyze

## 📁 Structure
```
NLP PROJECT/
├── app.py (backend)
├── index_updated.html (frontend)
├── requirements.txt
├── static/ (empty dir OK)
├── uploads/ (temp)
└── README.md
```

## 🔧 Troubleshooting

**pip error?**
```
python -m pip install --upgrade pip
pip install -r requirements.txt
```

**OCR for scanned PDFs (photo resumes):**
1. Download Tesseract: https://github.com/UB-Mannheim/tesseract/wiki → Windows installer
2. Install to `C:\\Program Files\\Tesseract-OCR\\`
3. Restart: Ctrl+C → `python app.py`
4. Test /health shows `"tesseract": "C:\\..."`

**Enhanced OCR now active in code (psm6 + upscale).**
2. Install to `C:\Program Files\Tesseract-OCR\`
3. Restart app.py

**No green dot?**
- Backend running? `python app.py`
- Port 5000 free?

## 🧪 Test with sample
```
# Run backend
python app.py

# Upload your PDF resume + this JD:
\"Senior Python Developer: Django/Flask, ML, AWS, 5+ years\"
```

Expected: Score 70-90% with skill chips (python, cloud), missing keywords shown.

## Next features
- CSV export
- Multi-JD batch
- Custom skills

**System ready! Fixed frontend/backend sync. Upload PDF + JD → instant NLP output.**
