import os
import json
import re
import warnings
import numpy as np
import pandas as pd
from bs4 import BeautifulSoup

# Suppress BeautifulSoup warnings for processing raw HTML fragments
warnings.filterwarnings("ignore", category=UserWarning, module="bs4")


def parse_owners(owner_str):
    """Convert SteamSpy owner bracket string (e.g., '200,000 .. 500,000') to numeric midpoint."""
    try:
        parts = str(owner_str).replace(",", "").split(" .. ")
        return (int(parts[0]) + int(parts[1])) / 2.0
    except Exception:
        return np.nan


def parse_primary_genre(genres_json_str):
    """Extract the primary genre description from the Steam Store JSON list."""
    try:
        genres = json.loads(genres_json_str)
        if isinstance(genres, list) and len(genres) > 0:
            return genres[0].get("description", "Unknown")
    except Exception:
        pass
    return "Unknown"


def parse_price_usd(row):
    """Extract price in USD from Steam Store price_overview JSON or fallback to SteamSpy cents."""
    try:
        po = json.loads(row.get("price_overview", "{}"))
        if isinstance(po, dict) and "final" in po:
            return round(float(po["final"]) / 100.0, 2)
    except Exception:
        pass
    try:
        spy_price = float(row.get("price", 0))
        return round(spy_price / 100.0, 2)
    except Exception:
        return 0.0


def parse_specs(html_str):
    """Strip HTML tags and extract Minimum RAM (GB), VRAM (GB), Storage (GB), and GPU string."""
    if not isinstance(html_str, str) or len(html_str.strip()) == 0:
        return pd.Series([np.nan, np.nan, np.nan, ""])

    clean_text = BeautifulSoup(html_str, "html.parser").get_text(separator=" ")

    # 1. Extract System RAM (GB or MB)
    ram = np.nan
    ram_gb_match = re.search(r"(\d+(?:\.\d+)?)\s*GB\s*RAM", clean_text, re.IGNORECASE)
    ram_mb_match = re.search(r"(\d+(?:\.\d+)?)\s*MB\s*RAM", clean_text, re.IGNORECASE)
    if ram_gb_match:
        ram = float(ram_gb_match.group(1))
    elif ram_mb_match:
        ram = round(float(ram_mb_match.group(1)) / 1024.0, 2)

    # 2. Extract Storage (GB or MB)
    storage = np.nan
    storage_gb_match = re.search(
        r"(\d+(?:\.\d+)?)\s*GB\s*(?:available\s*space|hard\s*drive|storage)",
        clean_text,
        re.IGNORECASE,
    )
    if storage_gb_match:
        storage = float(storage_gb_match.group(1))

    # 3. Extract Raw GPU String
    gpu_match = re.search(
        r"(?:Graphics|Video\s*Card|Video):\s*(.*?)(?:DirectX|Storage|Sound\s*Card|Network|Additional\s*Notes|$)",
        clean_text,
        re.IGNORECASE,
    )
    gpu_str = gpu_match.group(1).strip() if gpu_match else ""

    # 4. Extract Explicit VRAM or Impute from GPU Model
    vram = np.nan
    vram_gb_match = re.search(r"(\d+(?:\.\d+)?)\s*GB\s*VRAM", clean_text, re.IGNORECASE)
    gpu_inline_gb = re.search(r"(\d+)\s*GB", gpu_str, re.IGNORECASE) if gpu_str else None
    gpu_inline_mb = re.search(r"(\d+)\s*MB", gpu_str, re.IGNORECASE) if gpu_str else None

    if vram_gb_match:
        vram = float(vram_gb_match.group(1))
    elif gpu_inline_gb:
        vram = float(gpu_inline_gb.group(1))
    elif gpu_inline_mb:
        vram = round(float(gpu_inline_mb.group(1)) / 1024.0, 2)

    # Impute missing VRAM using common GPU model families
    if pd.isna(vram) and gpu_str:
        gpu_lower = gpu_str.lower()
        if any(x in gpu_lower for x in ["rtx 3080", "rtx 4070", "rx 6800", "rx 7700"]):
            vram = 12.0
        elif any(x in gpu_lower for x in ["rtx 2070", "rtx 2080", "rtx 3060", "rtx 3070", "rtx 4060", "rx 6600", "rx 6700", "gtx 1070", "gtx 1080"]):
            vram = 8.0
        elif any(x in gpu_lower for x in ["gtx 1060", "gtx 1660", "rtx 2060", "rx 5600"]):
            vram = 6.0
        elif any(x in gpu_lower for x in ["gtx 960", "gtx 970", "gtx 980", "gtx 1050", "gtx 1650", "rx 470", "rx 480", "rx 570", "rx 580", "r9 290", "r9 380"]):
            vram = 4.0
        elif any(x in gpu_lower for x in ["intel hd", "iris", "uhd", "gtx 650", "gtx 660", "gtx 750", "gtx 760", "gt 1030", "hd 7790", "hd 7850", "r7 "]):
            vram = 2.0
        elif any(x in gpu_lower for x in ["8800", "9800", "hd 4000", "hd 5000", "gt "]):
            vram = 1.0

    return pd.Series([ram, vram, storage, gpu_str])

def load_hw_survey_distributions(filepath="data/raw/hardware_survey_lookup.csv"):
    """Load scraped Steam Hardware Survey RAM & VRAM distributions and normalize shares."""
    if not os.path.exists(filepath):
        return None, None
    try:
        hw_df = pd.read_csv(filepath)
        if "size_gb" not in hw_df.columns or "share_pct" not in hw_df.columns:
            return None, None

        ram_df = hw_df[
            hw_df["category"].str.upper().str.contains("SYSTEM RAM", na=False)
            & hw_df["size_gb"].notna()
            & hw_df["share_pct"].notna()
        ].copy()
        vram_df = hw_df[
            hw_df["category"].str.upper().str.contains("VRAM", na=False)
            & hw_df["size_gb"].notna()
            & hw_df["share_pct"].notna()
        ].copy()

        if ram_df.empty or vram_df.empty:
            return None, None

        ram_df["weight"] = ram_df["share_pct"] / ram_df["share_pct"].sum()
        vram_df["weight"] = vram_df["share_pct"] / vram_df["share_pct"].sum()
        return ram_df, vram_df
    except Exception:
        return None, None

RAM_SURVEY_DF, VRAM_SURVEY_DF = load_hw_survey_distributions()

def compute_hw_accessibility(ram_gb, vram_gb):
    """
    Calculate % of Steam Hardware Survey users who meet both Minimum RAM and Minimum VRAM.
    Uses scraped data/raw/hardware_survey_lookup.csv when available, with empirical fallback.
    """
    if RAM_SURVEY_DF is not None and VRAM_SURVEY_DF is not None:
        ram_access = float(RAM_SURVEY_DF.loc[RAM_SURVEY_DF["size_gb"] >= ram_gb, "weight"].sum())
        vram_access = float(VRAM_SURVEY_DF.loc[VRAM_SURVEY_DF["size_gb"] >= vram_gb, "weight"].sum())
        return round(np.clip(ram_access * vram_access * 100.0, 1.0, 99.5), 1)

    # Fallback empirical cumulative share of Steam PCs
    ram_access = 0.985 if ram_gb <= 4 else (0.950 if ram_gb <= 8 else (0.850 if ram_gb <= 12 else (0.810 if ram_gb <= 16 else (0.340 if ram_gb <= 32 else 0.050))))
    vram_access = 0.970 if vram_gb <= 1 else (0.935 if vram_gb <= 2 else (0.860 if vram_gb <= 4 else (0.785 if vram_gb <= 6 else (0.640 if vram_gb <= 8 else (0.255 if vram_gb <= 12 else 0.085)))))
    return round(ram_access * vram_access * 100.0, 1)


def clean_and_parse_games():
    print("[Issue 5] Loading and filtering raw games data...")
    try:
        spy_df = pd.read_csv("data/raw/raw_steamspy.csv")
        app_df = pd.read_csv("data/raw/raw_steam_appdetails.csv")
    except FileNotFoundError:
        print("Raw data files not found. Ensure Issues 1 & 2 have been run.")
        return None

    # Merge on appid
    games_df = pd.merge(spy_df, app_df, on="appid", how="inner")

    # Filter Non-Games & Missing Minimum Specs
    games_df = games_df[games_df["type"] == "game"].copy()
    games_df = games_df[games_df["pc_requirements_minimum"].notna()]
    games_df = games_df[games_df["pc_requirements_minimum"].str.len() > 10]

    # Owners midpoint & log10 transformation
    games_df["owners_midpoint"] = games_df["owners"].apply(parse_owners)
    games_df = games_df.dropna(subset=["owners_midpoint"])
    games_df["estimated_owners_log"] = np.round(np.log10(games_df["owners_midpoint"]), 2)

    # Positive review percentage from SteamSpy aggregated counts
    total_votes = games_df["positive"] + games_df["negative"]
    games_df["positive_review_pct"] = np.where(
        total_votes > 0,
        np.round((games_df["positive"] / total_votes) * 100.0, 1),
        np.nan,
    )

    # Primary genre & USD price
    games_df["primary_genre"] = games_df["genres"].apply(parse_primary_genre)
    games_df["price_usd"] = games_df.apply(parse_price_usd, axis=1)

    print("[Issue 6] Stripping HTML and applying Regex parsing to minimum & recommended specs...")
    games_df[["min_ram_gb", "min_vram_gb", "min_storage_gb", "raw_gpu_str"]] = (
        games_df["pc_requirements_minimum"].apply(parse_specs)
    )
    games_df[["rec_ram_gb", "rec_vram_gb", "rec_storage_gb", "rec_gpu_str"]] = (
        games_df["pc_requirements_recommended"].apply(parse_specs)
    )

    # Impute remaining missing min_ram_gb / min_vram_gb with median so ML models don't fail on NaN
    games_df["min_ram_gb"] = games_df["min_ram_gb"].fillna(games_df["min_ram_gb"].median()).clip(lower=1.0, upper=64.0)
    games_df["min_vram_gb"] = games_df["min_vram_gb"].fillna(games_df["min_vram_gb"].median()).clip(lower=1.0, upper=24.0)

    # Categorize Hardware Spec Tier & Calculate Steam Hardware Survey Accessibility (%)
    games_df["hw_Tier"] = np.where(
        games_df["min_vram_gb"] <= 4,
        "Low Spec",
        np.where(games_df["min_vram_gb"] <= 6, "Mid Spec", "High Spec"),
    )
    games_df["hw_survey_accessibility_pct"] = games_df.apply(
        lambda r: compute_hw_accessibility(r["min_ram_gb"], r["min_vram_gb"]), axis=1
    )

    # Add app_id alias for compatibility with notebook cells
    games_df["app_id"] = games_df["appid"]

    os.makedirs("data", exist_ok=True)
    games_df.to_csv("data/cleaned_steam_games.csv", index=False)
    print(f"Saved {len(games_df)} cleaned games to data/cleaned_steam_games.csv")
    return games_df


def process_reviews(games_df=None):
    print("[Issue 7] Processing raw reviews (GetAppReviews/v1) for NLP flags, reviewer hardware, and refund risk...")
    try:
        reviews_df = pd.read_csv(
            "data/raw/raw_steam_reviews.csv",
            dtype={
                "appid": "Int64",
                "recommendationid": "Int64",
                "voted_up": "boolean",
                "received_for_free": "boolean",
                "refunded": "boolean",
                "playtime_at_review": "float64",
                "playtime_forever": "float64",
                "reviewer_ram_mb": "float64",
                "reviewer_vram_mb": "float64"
            },
            low_memory=False
        )
    except FileNotFoundError:
        print("raw_steam_reviews.csv not found. Ensure Issue 3 has been run.")
        return None

    # Drop any empty placeholder rows from failed API attempts
    if "recommendationid" in reviews_df.columns:
        reviews_df = reviews_df.dropna(subset=["recommendationid"]).copy()

    if len(reviews_df) == 0:
        print("No valid review rows found in raw_steam_reviews.csv.")
        return None

    # Standardize column aliases for notebook compatibility
    reviews_df["app_id"] = reviews_df["appid"].astype(int)
    reviews_df["review_text"] = reviews_df["review"].fillna("").astype(str)
    reviews_df["voted_up"] = reviews_df["voted_up"].astype(bool)

    # Engineer Playtime in Hours & Refund Window Proxy (< 2.0 hours + negative review OR explicit refunded flag)
    reviews_df["playtime_hours"] = np.round(reviews_df["playtime_at_review"].fillna(0) / 60.0, 2)
    reviews_df["playtime_hours"] = reviews_df["playtime_hours"].clip(upper=1000.0)
    reviews_df["playtime_hours_log"] = np.log1p(reviews_df["playtime_hours"])
    if "refunded" not in reviews_df.columns:
        reviews_df["refunded"] = False
    else:
        reviews_df["refunded"] = reviews_df["refunded"].fillna(False).astype(bool)

    reviews_df["is_refund_risk"] = (~reviews_df["voted_up"]) & (reviews_df["playtime_hours"] < 2.0)
    reviews_df["refund_window_risk"] = reviews_df["is_refund_risk"] | reviews_df["refunded"]

    # Normalize optional Reviewer PC Hardware attached via GetAppReviews/v1
    if "reviewer_ram_mb" in reviews_df.columns:
        reviews_df["reviewer_ram_gb"] = np.round(pd.to_numeric(reviews_df["reviewer_ram_mb"], errors="coerce") / 1024.0, 1)
    else:
        reviews_df["reviewer_ram_gb"] = np.nan

    if "reviewer_vram_mb" in reviews_df.columns:
        reviews_df["reviewer_vram_gb"] = np.round(pd.to_numeric(reviews_df["reviewer_vram_mb"], errors="coerce") / 1024.0, 1)
    else:
        reviews_df["reviewer_vram_gb"] = np.nan

    # NLP Keyword Flagging for technical performance complaints
    perf_pattern = re.compile(
        r"\b(lag|stutter|stuttering|fps|frame\s*rate|framedrop|frame\s*drops|crash|crashing|unoptimized|optimization|freeze|freezing)\b",
        re.IGNORECASE,
    )
    reviews_df["has_perf_complaint"] = reviews_df["review_text"].apply(lambda x: bool(perf_pattern.search(x)))

    # Merge game's min_vram_gb and min_ram_gb into reviews_df for ML Analysis 2
    if games_df is None and os.path.exists("data/cleaned_steam_games.csv"):
        games_df = pd.read_csv("data/cleaned_steam_games.csv")

    if games_df is not None:
        spec_cols = games_df[["appid", "min_ram_gb", "min_vram_gb", "hw_Tier"]].drop_duplicates(subset=["appid"])
        reviews_df = pd.merge(reviews_df, spec_cols, on="appid", how="left")
        reviews_df["min_vram_gb"] = reviews_df["min_vram_gb"].fillna(4.0)
        reviews_df["min_ram_gb"] = reviews_df["min_ram_gb"].fillna(8.0)

    # Aggregate to Game Level
    game_level_agg = (
        reviews_df.groupby("appid")
        .agg(
            total_reviews=("recommendationid", "count"),
            early_negative_reviews=("refund_window_risk", "sum"),
            explicit_refunds=("refunded", "sum"),
            perf_complaints=("has_perf_complaint", "sum"),
        )
        .reset_index()
    )

    game_level_agg["early_negative_rate"] = np.round(
        (game_level_agg["early_negative_reviews"] / game_level_agg["total_reviews"]) * 100.0, 2
    )
    game_level_agg["explicit_refund_rate"] = np.round(
        (game_level_agg["explicit_refunds"] / game_level_agg["total_reviews"]) * 100.0, 2
    )
    game_level_agg["perf_complaint_rate"] = np.round(
        (game_level_agg["perf_complaints"] / game_level_agg["total_reviews"]) * 100.0, 2
    )

    # Merge game-level review rates back into cleaned_steam_games.csv
    if games_df is not None:
        cols_to_merge = game_level_agg.columns.tolist()
        cols_to_drop = [col for col in cols_to_merge if col != "appid" and col in games_df.columns]
        games_df = games_df.drop(columns=cols_to_drop)

        games_df = pd.merge(
            games_df,
            game_level_agg,
            on="appid",
            how="left",
        )
        games_df["perf_complaint_rate"] = games_df["perf_complaint_rate"].fillna(0.0)
        games_df["early_negative_rate"] = games_df["early_negative_rate"].fillna(0.0)
        games_df.to_csv("data/cleaned_steam_games.csv", index=False)
        print("Merged game-level review metrics into data/cleaned_steam_games.csv")

    reviews_df.to_csv("data/cleaned_steam_reviews.csv", index=False)
    game_level_agg.to_csv("data/game_level_review_metrics.csv", index=False)

    print(f"Saved {len(reviews_df)} processed reviews to data/cleaned_steam_reviews.csv")
    print(f"Saved aggregated review metrics for {len(game_level_agg)} games to data/game_level_review_metrics.csv")
    return reviews_df


if __name__ == "__main__":
    cleaned_games = clean_and_parse_games()
    process_reviews(cleaned_games)