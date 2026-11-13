import pandas as pd
import numpy as np
import re
from bs4 import BeautifulSoup
import warnings

# Suppress BeautifulSoup warnings for processing raw fragments
warnings.filterwarnings("ignore", category=UserWarning, module='bs4')

def clean_and_parse_games():
    print("[Issue 5] Loading and filtering raw games data...")
    try:
        spy_df = pd.read_csv('data/raw/raw_steamspy.csv')
        app_df = pd.read_csv('data/raw/raw_steam_appdetails.csv')
    except FileNotFoundError:
        print("Raw data files not found. Ensure Issues 1 & 2 have been run.")
        return None

    # Merge on appid
    games_df = pd.merge(spy_df, app_df, on='appid', how='inner')

    # ISSUE 5: Filter Non-Games & Missing Specs
    games_df = games_df[games_df['type'] == 'game']
    
    # Filter out entries missing minimum system requirements
    games_df = games_df[games_df['pc_requirements_minimum'].notna()]
    games_df = games_df[games_df['pc_requirements_minimum'].str.len() > 10]

    # Convert owners brackets to numeric midpoints and apply base-10 log transform
    def parse_owners(owner_str):
        try:
            parts = str(owner_str).replace(',', '').split(' .. ')
            return (int(parts[0]) + int(parts[1])) / 2
        except:
            return np.nan
            
    games_df['owners_midpoint'] = games_df['owners'].apply(parse_owners)
    games_df = games_df.dropna(subset=['owners_midpoint'])
    games_df['estimated_owners_log'] = np.log10(games_df['owners_midpoint'])

    print("[Issue 6] Stripping HTML and applying Regex parsing to specs...")
    
    # ISSUE 6: HTML Stripping & Regex Parsing
    def parse_specs(html_str):
        if not isinstance(html_str, str):
            return pd.Series([np.nan, np.nan, np.nan, ""])
            
        # Strip HTML tags
        clean_text = BeautifulSoup(html_str, "html.parser").get_text(separator=" ")
        
        # Regex Extraction
        ram_match = re.search(r'(\d+)\s*GB\s*RAM', clean_text, re.IGNORECASE)
        vram_match = re.search(r'(\d+)\s*GB\s*VRAM', clean_text, re.IGNORECASE)
        storage_match = re.search(r'(\d+)\s*GB\s*available\s*space', clean_text, re.IGNORECASE)
        gpu_match = re.search(r'(?:Graphics|Video Card):\s*(.*?)(?:\n|DirectX|Storage|$)', clean_text, re.IGNORECASE)
        
        ram = float(ram_match.group(1)) if ram_match else np.nan
        vram = float(vram_match.group(1)) if vram_match else np.nan
        storage = float(storage_match.group(1)) if storage_match else np.nan
        gpu_str = gpu_match.group(1).strip() if gpu_match else ""
        
        # GPU mapping to impute missing VRAM
        if pd.isna(vram) and gpu_str:
            gpu_lower = gpu_str.lower()
            if any(x in gpu_lower for x in ['rtx 3060', 'rtx 4060', 'rx 6600']):
                vram = 8.0
            elif any(x in gpu_lower for x in ['gtx 1060', 'rtx 2060']):
                vram = 6.0
            elif any(x in gpu_lower for x in ['gtx 970', 'rx 570', 'rx 580']):
                vram = 4.0
            elif any(x in gpu_lower for x in ['intel hd', 'gtx 750', 'gtx 660']):
                vram = 2.0
                
        return pd.Series([ram, vram, storage, gpu_str])

    # Apply parsing to minimum specs
    games_df[['min_ram_gb', 'min_vram_gb', 'min_storage_gb', 'raw_gpu_str']] = games_df['pc_requirements_minimum'].apply(parse_specs)
    
    # Save cleaned games dataset
    games_df.to_csv('data/cleaned_steam_games.csv', index=False)
    print(f"Saved {len(games_df)} cleaned games to data/cleaned_steam_games.csv")
    return games_df

def process_reviews():
    print("[Issue 7] Processing raw reviews for NLP flags and refund risk...")
    try:
        reviews_df = pd.read_csv('data/raw/raw_steam_reviews.csv')
    except FileNotFoundError:
        print("raw_steam_reviews.csv not found. Ensure Issue 3 has been run.")
        return

    # ISSUE 7: Engineer Refund Proxy
    reviews_df['playtime_hours'] = reviews_df['playtime_at_review'] / 60.0
    reviews_df['is_refund_risk'] = (~reviews_df['voted_up']) & (reviews_df['playtime_hours'] < 2.0)
    
    # ISSUE 7: NLP Keyword Flagging
    perf_pattern = r'\b(lag|stutter|stuttering|fps|frame rate|framedrop|crash|crashing|unoptimized|optimization|freeze)\b'
    
    def check_perf_complaint(text):
        if not isinstance(text, str):
            return False
        # Lowercase and search for technical performance terms
        return bool(re.search(perf_pattern, text.lower()))

    reviews_df['has_perf_complaint'] = reviews_df['review'].apply(check_perf_complaint)
    
    # Aggregate to Game Level
    game_level_agg = reviews_df.groupby('appid').agg(
        total_reviews=('recommendationid', 'count'),
        early_negative_reviews=('is_refund_risk', 'sum'),
        perf_complaints=('has_perf_complaint', 'sum')
    ).reset_index()
    
    # Calculate rates
    game_level_agg['early_negative_rate'] = (game_level_agg['early_negative_reviews'] / game_level_agg['total_reviews']) * 100
    game_level_agg['perf_complaint_rate'] = (game_level_agg['perf_complaints'] / game_level_agg['total_reviews']) * 100
    
    # Save cleaned reviews and aggregated metrics
    reviews_df.to_csv('data/cleaned_steam_reviews.csv', index=False)
    game_level_agg.to_csv('data/game_level_review_metrics.csv', index=False)
    
    print(f"Saved {len(reviews_df)} processed reviews to data/cleaned_steam_reviews.csv")
    print(f"Saved aggregated review metrics for {len(game_level_agg)} games.")

if __name__ == "__main__":
    clean_and_parse_games()
    process_reviews()