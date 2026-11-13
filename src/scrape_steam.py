import requests
import pandas as pd
import time
import json
from bs4 import BeautifulSoup
from tqdm import tqdm  # Imported for progress tracking

# ==========================================
# ISSUE 1: Scrape Master AppID List (SteamSpy)
# ==========================================
def scrape_steamspy():
    genres = ['Action', 'RPG', 'Indie', 'Strategy', 'Simulation']
    master_games = []

    print("[Issue 1] Scraping SteamSpy for master list...")
    
    # Wrap the loop with tqdm to display a progress bar for the genres
    for genre in tqdm(genres, desc="SteamSpy Genres"):
        url = f"https://steamspy.com/api.php?request=genre&genre={genre}"
        response = requests.get(url)
        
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
        time.sleep(1.1)

    df = pd.DataFrame(master_games).drop_duplicates(subset='appid')
    df.to_csv('data/raw/raw_steamspy.csv', index=False)
    print(f"\n[Issue 1] Saved {len(df)} games to raw_steamspy.csv\n")
    
    return df['appid'].dropna().astype(int).tolist()

# ==========================================
# ISSUE 2: Scrape System Requirements (Steam Store)
# ==========================================
def scrape_steam_appdetails(appids):
    app_details = []
    print(f"[Issue 2] Scraping AppDetails for {len(appids)} games...")
    
    # tqdm automatically provides the counter, iteration speed, and ETA
    for appid in tqdm(appids, desc="AppDetails Scraper"):
        url = f"https://store.steampowered.com/api/appdetails?appids={appid}&cc=us&l=en"
        
        while True:
            response = requests.get(url, timeout=10)
            
            if response.status_code == 429:
                # Use tqdm.write instead of print to avoid breaking the progress bar UI
                tqdm.write(f"HTTP 429 hit at appid {appid}. Pausing 60 seconds...")
                time.sleep(60)
                continue
                
            elif response.status_code == 200:
                data = response.json()
                str_appid = str(appid)
                
                if data and str_appid in data and data[str_appid].get('success'):
                    game_data = data[str_appid]['data']
                    
                    if game_data.get('type') == 'game':
                        app_details.append({
                            'appid': appid,
                            'type': game_data.get('type'),
                            'pc_requirements_minimum': game_data.get('pc_requirements', {}).get('minimum', ''),
                            'pc_requirements_recommended': game_data.get('pc_requirements', {}).get('recommended', ''),
                            'genres': json.dumps(game_data.get('genres', [])),
                            'price_overview': json.dumps(game_data.get('price_overview', {})),
                            'release_date': game_data.get('release_date', {}).get('date', '')
                        })
                break
            else:
                break
                
        time.sleep(1.5)

    pd.DataFrame(app_details).to_csv('data/raw/raw_steam_appdetails.csv', index=False)
    print(f"\n[Issue 2] Saved AppDetails to raw_steam_appdetails.csv\n")

# ==========================================
# ISSUE 3: Scrape User Reviews & Playtime (Steam Reviews)
# ==========================================
def scrape_steam_reviews(appids):
    reviews_list = []
    print(f"[Issue 3] Scraping User Reviews for {len(appids)} games...")
    
    for appid in tqdm(appids, desc="User Reviews Scraper"):
        url = f"https://store.steampowered.com/appreviews/{appid}?json=1&language=english&num_per_page=100&filter=recent"
        response = requests.get(url)
        
        if response.status_code == 200:
            data = response.json()
            if 'reviews' in data:
                for r in data['reviews']:
                    author = r.get('author', {})
                    reviews_list.append({
                        'appid': appid,
                        'recommendationid': r.get('recommendationid'),
                        'voted_up': r.get('voted_up'),
                        'review': r.get('review'),
                        'playtime_at_review': author.get('playtime_at_review'),
                        'playtime_forever': author.get('playtime_forever'),
                        'received_for_free': r.get('received_for_free')
                    })
        time.sleep(1.5)

    pd.DataFrame(reviews_list).to_csv('data/raw/raw_steam_reviews.csv', index=False)
    print(f"\n[Issue 3] Saved Reviews to raw_steam_reviews.csv\n")

# ==========================================
# ISSUE 4: Collect Player Hardware Baseline (HW Survey)
# ==========================================
def scrape_hardware_survey():
    print(f"[Issue 4] Scraping Steam Hardware Survey...")
    url = "https://store.steampowered.com/hwsurvey/"
    response = requests.get(url)
    
    if response.status_code == 200:
        tables = pd.read_html(response.text)
        hw_df = pd.concat(tables, ignore_index=True)
        hw_df.to_csv('data/raw/hardware_survey_lookup.csv', index=False)
        print(f"[Issue 4] Saved Hardware Survey to hardware_survey_lookup.csv\n")
    else:
        print("[Issue 4] Failed to fetch Hardware Survey.")

# ==========================================
# PIPELINE EXECUTION
# ==========================================
if __name__ == "__main__":
    print("Starting Data Collection Pipeline...\n")
    
    # 1. Get Master List of AppIDs
    target_appids = scrape_steamspy()
    
    # 2. Get AppDetails using the scraped AppIDs
    scrape_steam_appdetails(target_appids)
    
    # 3. Get Reviews using the scraped AppIDs
    scrape_steam_reviews(target_appids)
    
    # 4. Get Hardware Survey Baseline
    scrape_hardware_survey()
    
    print("Pipeline Execution Complete!")