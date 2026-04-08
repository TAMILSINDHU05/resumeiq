# ResumeIQ Issue Fix Tracker
Progress: 0/8 - Fixing OCR, JSON undefined, app crash

## Steps:
1. ✅ Gather info (done)
2. [ ] Check deps/Tesseract status
3. [ ] Edit app.py for robust /analyze JSON error handling, fix port print, OCR fallback
4. [ ] Edit README.md with Tesseract install guide
5. [ ] Test `python app.py` → server starts
6. [ ] Test `curl localhost:5000/health` → JSON with status
7. [ ] Frontend test → green dot, no JSON undefined
8. [ ] Full test scanned PDF → text extract → score → complete

**Target:** App starts, handles scanned PDFs via OCR or fallback, always JSON response.

