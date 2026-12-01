# Bio-OSINT Monitor by coreLNC

Pulls public outbreak RSS feeds, filters for pathogens, locations and case counts, and shows them in a Streamlit dashboard.

## Run
    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    streamlit run app.py

## Add feeds
Put one RSS URL per line in `feeds.txt`.

## Copilot (Gemini)
The chat copilot needs a free Gemini API key from https://aistudio.google.com.

    export GEMINI_API_KEY="your-key"
    streamlit run app.py

Never commit your key. The copilot only sends public headlines, links and summary counts to Gemini.
