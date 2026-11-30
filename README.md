# MLDM Tracker – Conferences & EU Funding Calls

A dashboard that lists upcoming conference deadlines and open/forthcoming EU funding calls, filtered with keywords. The keywords for each person are stored in their own browser.

**Dashboard:** https://alexandertjh.github.io/SBA_scripts/ (the address changes if the repository moves to another account)

## How it works

1. **Every Monday at 05:00 UTC**, the GitHub Action `.github/workflows/generate_data.yml` runs two scripts:
   - `scripts/conferences_tracker.py` collects all upcoming deadlines from [sec-deadlines](https://sec-deadlines.github.io/) and [huggingface/ai-deadlines](https://github.com/huggingface/ai-deadlines). The results go to `data/conferences.json`.
   - `scripts/eu_calls_tracker.py` collects all *Open* and *Forthcoming* calls from the EU Funding & Tenders portal (SEDIA API). The results go to `data/eu_calls.json`.
2. The scripts do **not** filter by keyword. They save everything.
3. `index.html` (served by GitHub Pages) loads both files and filters them with the keywords in the reader's browser.

To run the scrape immediately, go to **Actions → Generate Tracker JSON Data → Run workflow**.

## Keywords

- Add a keyword by typing it in a box and pressing Enter. Remove one with ×. Changes take effect instantly.
- Keywords are saved **in that browser only**, using localStorage. Each person has their own.
- **Copy my keyword link** creates a link with the keywords built in. Opening that link loads the keywords and saves them in that browser. Use it to switch devices or to share a set of keywords.
- **Export / Import keywords** saves or loads a backup `.json` file.
- **Defaults** are what a new visitor sees on first visit. To change them, edit `DEFAULT_KEYWORDS` near the top of the `<script>` in `index.html`. People who have already saved their own keywords are not affected.

Keywords match whole words and ignore upper/lower case and hyphens. For example, `machine learning` matches "Machine-Learning", but `ai` does not match "maintain".

## Maintenance notes

- If a source is down, its scraper keeps last week's file instead of writing an empty one. The other file is still updated.
- **If the repository is transferred** to another account, update `REPO_RAW` and `PAGES_URL` near the top of `index.html`, then re-enable GitHub Pages (Settings → Pages → Deploy from branch `main`, folder `/ (root)`).
- In public repositories, GitHub pauses scheduled workflows after 60 days without repository activity. If the weekly update stops, re-enable it under **Actions**.
