# FocusStudy

FocusStudy is a Streamlit study helper prototype that:
- Uploads notes (PDF)
- Generates a fill-in-the-blank quiz from uploaded notes (rule-based)
- Generates flashcards from uploaded notes (Term: definition)
- Tracks study sessions (timer)
- Shows a weekly report (stats + chart)
- Saves reminder settings (SMS sending planned)

## How to run (Windows)
1) Install Python 3
2) Install dependencies:
   py -m pip install -r requirements.txt
3) Run the app:
   py -m streamlit run app.py

## Notes
- Quiz generation (Version 1) uses rule-based fill-in-the-blank:
  sentence split -> pick a keyword -> replace with blank.
- Flashcards (Version 1) extract "Term: definition" lines from notes.