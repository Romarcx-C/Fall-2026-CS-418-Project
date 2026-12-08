# Steam PC Hardware to Game Success Analysis

**Course:** CS 418 – Introduction to Data Science (Fall 2026)  
**Group:** Group 14 (Undergraduate)  
**Repository:** [https://github.com/Romarcx-C/Fall-2026-CS-418-Project](https://www.google.com/search?q=https://github.com/Romarcx-C/Fall-2026-CS-418-Project)

---

## Team Members

- **Romarcx Corpuz** – `rcorp2@uic.edu` | [@Romarcx-C](https://github.com/Romarcx-C)
- **Andrew Yoe** – `ayoe@uic.edu` | [@ayoeuic](https://www.google.com/search?q=https://github.com/ayoeuic)
- **Davon Nesbit** – `dnesb2@uic.edu` | [@dnesb2](https://github.com/dnesb2)
- **Ali Syed** – `asyed80@uic.edu` | [@asyed80](https://www.google.com/search?q=https://github.com/asyed80)

---

## Project Overview & Problem Statement

How do a PC game's genre tags and minimum/recommended hardware specifications—when benchmarked against real-world player hardware distributions from the Steam Hardware Survey—impact its overall commercial reach, critical reception, and early refund risk?

Using a cleaned dataset of **1,320 Steam games** and **115,433 user reviews** (including **12,245 reviews** with self-reported reviewer PC specs), this project investigates three core dimensions of game success:

1. **Player Adoption & Commercial Reach:** Estimated owner counts (`owners_midpoint`, `estimated_owners_log`) across Low-, Mid-, and High-Spec hardware tiers.
2. **Review Sentiment & Optimization Backlash:** Positive review ratios (`positive_review_pct`) and NLP-detected technical performance complaints (`lag`, `stutter`, `fps`, `crash`, `unoptimized`).
3. **Player Retention & Refund Risk:** Early negative reviews inside Steam's 2-hour automated refund window (`playtime_at_review < 120` minutes paired with negative sentiment) alongside Valve's explicit `refunded` boolean flag.

---

## Key Findings

- **High Minimum Specs Constrain Market Reach:** Low-Spec (`<=4 GB VRAM`, `n = 1,227`) and Mid-Spec (`5–6 GB VRAM`, `n = 70`) games both achieve **1.5M** median owners, whereas High-Spec (`8+ GB VRAM`, `n = 23`) titles drop **76.7%** to **350K** median owners.
- **8 GB VRAM Triggers a Statistically Verified Optimization Cliff:** Performance-complaint rates average **3.2%** across `1–6 GB` VRAM tiers but jump to **8.7%** at `8 GB` VRAM, confirmed via Bonferroni-corrected Kruskal–Wallis ($H = 16.433, p_{\text{bonf}} = 0.0014$) and Mann–Whitney U tests ($p_{\text{bonf}} = 0.00026$, rank-biserial $r = +0.484$).
- **Negative Sentiment Nearly Triples Inside the 2-Hour Refund Window:** **47.5%** of reviews written under 2 hours are negative compared to **16.2%** at `>=2` hours (**2.93×** multiplier), validating our behavioral refund-risk proxy (`9,313` risk reviews including `555` explicit refunds).
- **Hardware & Pricing Predict Reach Far Better Than Sentiment:** Hardware specs, price, and multi-label genres explain only **2.2%** of review-sentiment variance (ML 1: Ridge RMSE `16.78` vs. Dummy `17.05`), but explain **34.8%** of commercial-reach variance in ML 3 (`GradientBoostingRegressor` Test $R^2 = 0.3479$, RMSE `0.7801` vs. Dummy `0.9661`; `RandomForestRegressor` 5-Fold CV $R^2 = 0.3276$), with `hw_survey_accessibility_pct` ranking as the **#3** predictor behind pricing and Indie/F2P positioning.
- **Pre-Launch Specs Provide Early-Warning Triage for Performance Backlash:** In ML / Stat 4, balanced `LogisticRegression` predicts top-quartile performance-complaint risk (`>=4.0%`) with **Test ROC-AUC = 0.664** (5-Fold CV AUC `0.628`) and **Macro F1 = 0.586** vs. `0.417` for `DummyClassifier` (`PR-AUC = 0.424` vs. `0.284` base rate).

---

## Data Sources

Our pipeline collects, cleans, and merges records across **four** sources keyed on Steam's unique `appid`:

1. **Steam Store Web API (`appdetails`):** Unstructured HTML `pc_requirements` (minimum/recommended CPU, GPU, RAM, storage), multi-label `genres` JSON arrays, release dates, and USD pricing.
2. **Steamworks User Reviews Service API (`IUserReviewsService/GetAppReviews/v1/`):** Migrated from the retired `/appreviews/` Store endpoint (deprecated Oct 22, 2026) to capture review text (`review`), sentiment (`voted_up`), `playtime_at_review`, explicit `refunded` status, and optional reviewer PC hardware specs (`reviewer_ram_gb`, `reviewer_vram_gb`).
3. **Steam Hardware & Software Survey:** Real-world player RAM, VRAM, and GPU market-share distributions used to compute each game's hardware accessibility score (`hw_survey_accessibility_pct`).
4. **SteamSpy API:** Master game list across major genres, estimated owner brackets, average/median playtime, and aggregated positive/negative review counts.

---

## Analysis Pipeline (Final Report)

1. **Data Collection & Normalization (`src/scrape_steam.py`, `src/clean_normalize.py`):**
   - Throttled, checkpointed scraping via `curl_cffi` and `tqdm`.
   - HTML stripping (`BeautifulSoup`) and regex parsing of `pc_requirements` into numeric RAM/VRAM/storage features, GPU-family VRAM lookup mapping, outlier filtering (`rec_storage_gb < 1000`, `rec_vram_gb <= 64`), and multi-label parsing of the top 8 Steam genres.
2. **Hypothesis-Driven Visualizations (9 Total in `CS418_Group14_Final_Report.ipynb`):**
   - Viz 1: Minimum Hardware Spec Tier vs. Estimated Owner Count
   - Viz 2: Steam Hardware Survey Accessibility vs. Positive Review Percentage
   - Viz 3: NLP Performance Complaint Rate by Minimum VRAM Tier
   - Viz 4: Review Playtime Distribution vs. Steam's 2-Hour Refund Window
   - Viz 5: Multi-Label Genre × Minimum RAM Tier Heatmap of Review Sentiment
   - Viz 6: Reviewer Hardware Gap vs. Review Sentiment & Performance Complaints
   - Viz 7: Steam Hardware Survey vs. Game Hardware Requirements
   - Viz 8: Early Negative Rate & Explicit Refund Rate Across Hardware Tiers
   - Viz 9: Release Year Trends in Minimum Hardware Requirements vs. Review Sentiment
3. **Machine Learning & Statistical Analyses (4 Total in `CS418_Group14_Final_Report.ipynb`):**
   - **ML 1:** Standardized `RidgeCV` & `RandomForestRegressor` vs. `DummyRegressor` predicting `positive_review_pct`.
   - **ML 2:** Leak-free TF-IDF (1,000 unigrams + bigrams) + hardware `LogisticRegression` vs. `DummyClassifier` predicting early refund-window risk (`<2h` negative reviews).
   - **ML 3:** Standardized `RidgeCV`, `RandomForestRegressor`, and `GradientBoostingRegressor` vs. `DummyRegressor` predicting commercial reach (`estimated_owners_log`) with 5-fold CV.
   - **ML / Stat 4:** Bonferroni-corrected Kruskal–Wallis & Mann–Whitney U hypothesis tests (with $\epsilon^2$ and rank-biserial $r$ effect sizes) across hardware/VRAM tiers, plus balanced `LogisticRegression`, `RandomForestClassifier`, and `GradientBoostingClassifier` vs. `DummyClassifier` predicting top-quartile performance-complaint risk.

---

## Repository Structure

```text
Fall-2026-CS-418-Project/
├── data/
│   ├── cleaned_steam_games.csv          # Cleaned game metadata, normalized specs & owner tiers
│   ├── cleaned_steam_reviews.csv        # Cleaned user reviews, playtime, refund & NLP flags
│   ├── game_level_review_metrics.csv    # Aggregated per-game review & complaint rates
│   ├── Steam DB.csv                     # Supplementary SteamDB reference table
│   ├── steam.csv                        # Steam Hardware Survey reference snapshot
│   ├── steam1.csv                       # Supplementary Steam Hardware Survey table
│   └── image.png                        # Reference graphic
├── src/
│   ├── scrape_steam.py                  # API scraper (Steam Store, Steamworks Reviews, SteamSpy)
│   └── clean_normalize.py               # HTML/Regex spec parser & feature engineering
├── CS418_Group14_Final_Report.ipynb     # Final Report Notebook (EDA, 9 Visuals, 4 ML/Stat Analyses)
├── CS418_Group14_Progress_Report.ipynb  # Progress Report Notebook (EDA, 5 Visuals, 2 ML Models)
├── CS 418 Group 14 - Proposal.pdf       # Initial Project Proposal & Pitch Slides
├── FinalPresentation.pdf                # Final Project Presentation Slides
├── requirements.txt                     # Python dependencies
└── README.md                            # Project documentation
```

---

## Getting Started & Reproduction

### 1. Install Dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Run the Final Report Notebook

All cleaned datasets are included under `data/`, so you can reproduce every visualization and ML/statistical analysis immediately:

```bash
jupyter notebook CS418_Group14_Final_Report.ipynb
```

### 3. (Optional) Re-Run Data Collection & Cleaning

To re-scrape fresh data from Steam, set `STEAM_API_KEY` in a `.env` file at the repository root and run:

```bash
python src/scrape_steam.py
python src/clean_normalize.py
```
