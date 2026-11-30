# Steam PC Hardware to Game Success Analysis

**Course:** CS 418 – Introduction to Data Science (Fall 2026)  
**Group:** Group 14  
**Repository:** [https://github.com/Romarcx-C/Fall-2026-CS-418-Project](https://github.com/Romarcx-C/Fall-2026-CS-418-Project)  
**Slides:** [https://uic365-my.sharepoint.com/:p:/r/personal/ayoe_uic_edu/Documents/final%20project.pptx?d=wbfa5269c16c44a50ad1de4c3e06600a6&csf=1&web=1&e=8MIoQj](https://uic365-my.sharepoint.com/:p:/r/personal/ayoe_uic_edu/Documents/final%20project.pptx?d=wbfa5269c16c44a50ad1de4c3e06600a6&csf=1&web=1&e=8MIoQj)

---

## Team Members

- **Romarcx Corpuz** – `rcorp2@uic.edu` | [@Romarcx-C](https://github.com/Romarcx-C)
- **Andrew Yoe** – `ayoe@uic.edu` | [@ayoeuic](https://github.com/ayoeuic)
- **Davon Nesbit** – `dnesb2@uic.edu` | [@dnesb2](https://github.com/dnesb2)
- **Ali Syed** – `asyed80@uic.edu` | [@asyed80](https://github.com/asyed80)

---

## Project Overview & Problem Statement

How do a PC game's genre tags and minimum/recommended hardware specifications—when compared against real-world player hardware distributions—impact its overall commercial and critical success?

This project investigates the relationship between PC hardware requirements and key success metrics across thousands of Steam games, including:

1. **Player Adoption & Commercial Reach:** Total player counts and estimated copies owned across different hardware tiers.
2. **Review Sentiment & Optimization Complaints:** Overall positive/negative review ratios and the prevalence of technical performance complaints (`lag`, `stutter`, `fps`, `crash`, `unoptimized`) in user reviews.
3. **Player Retention & Refund Risk:** Early player attrition within Steam's 2-hour automated refund window (`playtime_at_review < 120` minutes paired with negative sentiment, plus Valve's explicit `refunded` boolean flag).

### Core Hypotheses

- Games with low-to-mid minimum hardware specifications achieve broader player adoption and higher owner counts among mainstream PC gamers compared to hardware-intensive titles.
- Games whose minimum specifications exclude a large percentage of the **Steam Hardware Survey** experience higher rates of performance-related negative reviews and higher early refund-window attrition, though users with high-end hardware exhibit lower return rates on demanding titles.

---

## Data Sources

Our data pipeline collects, cleans, and merges records across five sources using Steam's unique `appid`:

1. **Steam Store Web API (`appdetails`):**
   - Unstructured HTML system requirements (`pc_requirements`: Minimum and Recommended CPU, GPU, RAM, Storage)
   - Genre tags and categories
   - Game metadata (release date, price in USD)
2. **Steamworks User Reviews Service API (`IUserReviewsService/GetAppReviews/v1/`):**
   - Migrated from the retired `/appreviews/` Store endpoint (deprecated Oct 22, 2026) to the structured `input_json` service endpoint.
   - Raw user review text (`review`) and sentiment (`voted_up`: Positive / Negative)
   - Player playtime (`playtime_at_review` and `playtime_forever` in minutes)
   - Explicit refund status (`refunded`: boolean) and optional attached reviewer PC specs (`hardware`: `adapter_description` GPU, `system_ram`, `vram_size`)
3. **Steam Hardware & Software Survey:**
   - Real-world player hardware market share (System RAM, VRAM, and GPU distribution tiers) used to compute each game's hardware accessibility score (`hw_survey_accessibility_pct`).
4. **SteamSpy API:**
   - Master game list across major genres (`Action`, `RPG`, `Indie`, `Strategy`, `Simulation`), estimated owner brackets, average/median playtime, and aggregated positive/negative review counts.

---

## Methodology & Technical Pipeline

1. **Data Collection & API Scraping:** Python scripts (`requests`) query SteamSpy and Steam APIs with rate-limit throttling and checkpointing.
2. **Data Cleaning & Normalization:**
   - Strip HTML tags from `pc_requirements` using `BeautifulSoup` and extract structured numeric features (Minimum RAM in GB, Minimum VRAM in GB, Storage in GB, and GPU tier percentiles) via regular expressions.
   - Map extracted specs against the Steam Hardware Survey to calculate the **% of Steam Users Meeting Minimum Specs**.
   - Engineer a **Refund-Window Risk Proxy** by flagging negative reviews submitted with under 2.0 hours (120 minutes) of playtime.
3. **Exploratory Data Analysis (EDA) & Visualization:**
   - Analyze distributions and correlations across hardware tiers, genres, review scores, and player counts using `matplotlib` and `seaborn`.
4. **Machine Learning & Statistical Modeling (`scikit-learn`):**
   - **Regression Analysis:** Linear / Ridge Regression models (compared against a `DummyRegressor` mean baseline) to predict review sentiment and log-transformed owner counts from hardware specs and genre tags.
   - **Natural Language Processing (NLP) & Classification:** TF-IDF vectorization on raw review text combined with hardware tier features to classify performance complaints and early refund-window risk using Logistic Regression / Random Forest (compared against a `DummyClassifier` majority-class baseline).

---

## Repository Structure

```text
Fall-2026-CS-418-Project/
├── data/
│   ├── raw/                             # Raw JSON/CSV dumps from Steam & SteamSpy APIs
│   ├── cleaned_steam_games.csv          # Cleaned game metadata, normalized specs & owner tiers
│   ├── cleaned_steam_reviews.csv        # Cleaned user reviews, playtime & NLP flags
│   └── hardware_survey_lookup.csv       # Steam Hardware Survey RAM/VRAM/GPU percentages
├── src/
│   ├── scrape_steam.py                  # API collection scripts (Steam Store, Reviews, SteamSpy)
│   └── clean_normalize.py               # HTML/Regex parser for pc_requirements & feature engineering
├── CS418_Group14_Progress_Report.ipynb  # CS 418 Progress Report (EDA, 5 Visualizations, 2 ML Models)
├── Proposal_Group14.pdf                 # Initial Project Proposal & Pitch Slides
├── requirements.txt                     # Python dependencies
└── README.md                            # Project documentation
```
