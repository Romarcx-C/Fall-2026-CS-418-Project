import os
from curl_cffi import requests
import urllib.parse
import pandas as pd
import time
import json
from tqdm import tqdm

# Ensure the data directory exists
os.makedirs('data/raw', exist_ok=True)

# ==========================================
# BROWSER SPOOFING SESSION CONFIGURATION
# ==========================================
def get_steam_session():
    """Creates a session that mimics Chrome's TLS fingerprint to bypass Akamai."""
    # impersonate="chrome110" fakes a real browser handshake perfectly
    session = requests.Session(impersonate="chrome110")
    return session

def get_remaining_appids(filepath, target_appids):
    if os.path.exists(filepath):
        try:
            df = pd.read_csv(filepath, usecols=['appid'])
            scraped_appids = set(df['appid'].dropna().astype(int))
            remaining = [a for a in target_appids if a not in scraped_appids]
            return remaining
        except Exception as e:
            print(f"Error reading {filepath}: {e}. Starting from scratch.")
    return target_appids

# ==========================================
# ISSUE 1: Scrape Master AppID List (SteamSpy)
# ==========================================
def get_master_list():
    filepath = 'data/raw/raw_steamspy.csv'
    
    if os.path.exists(filepath):
        print("[Issue 1] Found existing raw_steamspy.csv. Loading AppIDs...")
        df = pd.read_csv(filepath)
        return df['appid'].dropna().astype(int).tolist()

    genres = ['Action', 'RPG', 'Indie', 'Strategy', 'Simulation']
    master_games = []
    session = get_steam_session()

    print("[Issue 1] Scraping SteamSpy for master list...")
    for genre in tqdm(genres, desc="SteamSpy Genres"):
        url = f"https://steamspy.com/api.php?request=genre&genre={genre}"
        try:
            response = session.get(url, timeout=20)
            if response.status_code == 200:
                for appid, info in response.json().items():
                    master_games.append({
                        'appid': info.get('appid'),
                        'name': info.get('name'),
                        'owners': info.get('owners'),
                        'positive': info.get('positive'),
                        'negative': info.get('negative'),
                        'average_forever': info.get('average_forever'),
                        'median_forever': info.get('median_forever'),
                        'price': info.get('price')
                    })
        except Exception as e:
            tqdm.write(f"Failed to fetch genre {genre}: {e}")
        time.sleep(1.1)

    df = pd.DataFrame(master_games).drop_duplicates(subset='appid')
    df.to_csv(filepath, index=False)
    print(f"\n[Issue 1] Saved {len(df)} games to raw_steamspy.csv\n")
    return df['appid'].dropna().astype(int).tolist()

# ==========================================
# ISSUE 2: Scrape System Requirements (Steam Store)
# ==========================================
def scrape_steam_appdetails(target_appids):
    filepath = 'data/raw/raw_steam_appdetails.csv'
    remaining_appids = get_remaining_appids(filepath, target_appids)
    
    if not remaining_appids:
        print("[Issue 2] All AppDetails already scraped. Skipping.")
        return

    print(f"[Issue 2] Scraping AppDetails for {len(remaining_appids)} remaining games...")
    session = get_steam_session()
    
    for appid in tqdm(remaining_appids, desc="AppDetails Scraper"):
        url = f"https://store.steampowered.com/api/appdetails?appids={appid}&cc=us&l=en"
        extracted = None
        success = False
        attempts = 0
        
        while attempts < 3:
            attempts += 1
            try:
                response = session.get(url, timeout=20)
                
                if response.status_code == 200:
                    try:
                        data = response.json()
                        success = True
                        str_appid = str(appid)
                        
                        if data and str_appid in data and data[str_appid].get('success'):
                            game_data = data[str_appid]['data']
                            if game_data.get('type') == 'game':
                                extracted = {
                                    'appid': appid,
                                    'type': game_data.get('type'),
                                    'pc_requirements_minimum': game_data.get('pc_requirements', {}).get('minimum', ''),
                                    'pc_requirements_recommended': game_data.get('pc_requirements', {}).get('recommended', ''),
                                    'genres': json.dumps(game_data.get('genres', [])),
                                    'price_overview': json.dumps(game_data.get('price_overview', {})),
                                    'release_date': game_data.get('release_date', {}).get('date', '')
                                }
                        break
                    except ValueError:
                        tqdm.write(f"Akamai Bot Protection hit for appid {appid}. Pausing 60s...")
                        time.sleep(60)
                        continue
                        
                elif response.status_code == 429:
                    tqdm.write(f"HTTP 429 hit. Steam is rate-limiting. Pausing 60 seconds...")
                    time.sleep(60)
                    continue
                else:
                    break
                    
            except Exception as e:
                tqdm.write(f"Network error on appid {appid}: {e}")
                time.sleep(2)
                
        if success:
            if extracted is None:
                extracted = {'appid': appid} 
            df_row = pd.DataFrame([extracted])
            df_row.to_csv(filepath, mode='a', header=not os.path.exists(filepath), index=False)
            
        time.sleep(1.5)

    print(f"\n[Issue 2] AppDetails collection complete.\n")

# ==========================================
# ISSUE 3: Scrape User Reviews & Playtime (Steam Web API v1)
# ==========================================
def get_remaining_review_appids(filepath, target_appids):
    """Only mark an appid as scraped if it actually has valid review rows."""
    if os.path.exists(filepath):
        try:
            df = pd.read_csv(filepath, usecols=['appid', 'recommendationid'])
            valid_df = df.dropna(subset=['recommendationid'])
            scraped_appids = set(valid_df['appid'].dropna().astype(int))
            return [a for a in target_appids if a not in scraped_appids]
        except Exception as e:
            print(f"Error reading {filepath}: {e}. Starting from scratch.")
    return target_appids

def scrape_steam_reviews(target_appids, steam_api_key=None):
    filepath = 'data/raw/raw_steam_reviews.csv'
    
    # Filter target_appids to only valid games from Issue 2 (raw_steam_appdetails.csv)
    appdetails_path = 'data/raw/raw_steam_appdetails.csv'
    if os.path.exists(appdetails_path):
        df_apps = pd.read_csv(appdetails_path)
        if 'type' in df_apps.columns:
            valid_games = set(df_apps[df_apps['type'] == 'game']['appid'].dropna().astype(int))
            target_appids = [a for a in target_appids if a in valid_games]

    remaining_appids = get_remaining_review_appids(filepath, target_appids)
    
    if not remaining_appids:
        print("[Issue 3] All Reviews already scraped. Skipping.")
        return

    print(f"[Issue 3] Scraping User Reviews for {len(remaining_appids)} remaining games...")
    session = get_steam_session()
    base_url = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/"
    
    for appid in tqdm(remaining_appids, desc="User Reviews Scraper"):
        # filter: 0 = Helpful, 1 = Recent, 2 = Updated
        # review_type: 0 = All, 1 = Positive, 2 = Negative
        # purchase_type: 0 = Steam, 1 = All, 2 = Non-Steam
        payload = {
            "appid": int(appid),
            "filter": 1,                  # 1 = Recent (replaces filter='recent')
            "languages": ["english"],     # Array of language strings
            "day_range": 0,               # 0 = No time limit
            "cursor": "*",                # Initial pagination cursor
            "review_type": 0,             # 0 = All reviews
            "purchase_type": 1,           # 1 = All purchase types
            "num_per_page": 100,
            "filter_offtopic_activity": False
        }
        
        params = {"input_json": json.dumps(payload)}
        if steam_api_key:
            params["key"] = steam_api_key

        reviews_list = []
        attempts = 0
        
        while attempts < 3:
            attempts += 1
            try:
                response = session.get(base_url, params=params, timeout=20)
                
                if response.status_code == 200:
                    try:
                        data = response.json()
                        # New endpoint wraps results inside 'response'
                        resp_obj = data.get('response', data)
                        reviews = resp_obj.get('reviews', [])
                        
                        for r in reviews:
                            author = r.get('author', {})
                            hw = r.get('hardware', {})
                            reviews_list.append({
                                'appid': appid,
                                'recommendationid': r.get('recommendationid'),
                                'voted_up': r.get('voted_up'),
                                'review': r.get('review'),
                                'playtime_at_review': author.get('playtime_at_review'),
                                'playtime_forever': author.get('playtime_forever'),
                                'received_for_free': r.get('received_for_free'),
                                'refunded': r.get('refunded', False),
                                'reviewer_gpu': hw.get('adapter_description', ''),
                                'reviewer_ram_mb': hw.get('system_ram', None),
                                'reviewer_vram_mb': hw.get('vram_size', None)
                            })
                        break
                        
                    except ValueError:
                        tqdm.write(f"Non-JSON response on appid {appid}. Pausing 60s...")
                        time.sleep(60)
                        continue
                        
                elif response.status_code == 429:
                    tqdm.write(f"HTTP 429 rate limit hit on appid {appid}. Pausing 60s...")
                    time.sleep(60)
                    continue
                else:
                    tqdm.write(f"HTTP {response.status_code} on appid {appid}: {response.text[:120]}")
                    break
                    
            except Exception as e:
                tqdm.write(f"Network error on reviews for appid {appid}: {e}")
                time.sleep(3)
                
        # Only write to CSV if actual reviews were returned so failed calls can be retried
        if reviews_list:
            df_row = pd.DataFrame(reviews_list)
            df_row.to_csv(filepath, mode='a', header=not os.path.exists(filepath), index=False)
            
        time.sleep(2.0)  # Anonymous calls on GetAppReviews have a stricter rate limit than with a key

    print(f"\n[Issue 3] Reviews collection complete.\n")

# ==========================================
# ISSUE 4: Collect Player Hardware Baseline (HW Survey)
# ==========================================
def scrape_hardware_survey():
    filepath = 'data/raw/hardware_survey_lookup.csv'
    if os.path.exists(filepath):
        print("[Issue 4] Hardware Survey already scraped. Skipping.")
        return

    print(f"[Issue 4] Scraping Steam Hardware Survey...")
    url = "https://store.steampowered.com/hwsurvey/"
    session = get_steam_session()
    
    try:
        response = session.get(url, timeout=20)
        tables = pd.read_html(response.text)
        hw_df = pd.concat(tables, ignore_index=True)
        hw_df.to_csv(filepath, index=False)
        print(f"[Issue 4] Saved Hardware Survey to hardware_survey_lookup.csv\n")
    except Exception as e:
        print(f"[Issue 4] Failed to fetch Hardware Survey: {e}")

# ==========================================
# PIPELINE EXECUTION
# ==========================================
if __name__ == "__main__":
    print("Starting Resumable Data Collection Pipeline...\n")
    
    target_appids = get_master_list()
    scrape_steam_appdetails(target_appids)
    scrape_steam_reviews(target_appids)
    scrape_hardware_survey()
    
    print("Pipeline Execution Complete!")