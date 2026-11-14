import io
import re
import os
from dotenv import load_dotenv
from curl_cffi import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
import json
from tqdm import tqdm

load_dotenv()
steam_key = os.getenv("STEAM_API_KEY")

print("My key starts with:", steam_key[:4])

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
    """Mark an appid as scraped if it is recorded in raw_steam_reviews.csv (including 0-review placeholders)."""
    if os.path.exists(filepath):
        try:
            df = pd.read_csv(filepath, usecols=['appid'])
            scraped_appids = set(df['appid'].dropna().astype(int))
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
        current_cursor = "*"
        reviews_list = []
        api_call_succeeded = False
        
        while True:
            payload = {
                "appid": int(appid),
                "filter": 1,
                "languages": ["english"],
                "day_range": 0,
                "cursor": current_cursor,
                "review_type": 0,
                "purchase_type": 1,
                "num_per_page": 100,
                "filter_offtopic_activity": False
            }
            
            params = {"input_json": json.dumps(payload)}
            if steam_api_key:
                params["key"] = steam_api_key

            page_success = False
            attempts = 0
            new_cursor = current_cursor
            page_reviews_count = 0
            
            while attempts < 3:
                attempts += 1
                try:
                    response = session.get(base_url, params=params, timeout=20)
                    
                    if response.status_code == 200:
                        try:
                            data = response.json()
                            api_call_succeeded = True
                            page_success = True
                            
                            resp_obj = data.get('response', data)
                            reviews = resp_obj.get('reviews', [])
                            page_reviews_count = len(reviews)
                            
                            # Extract the cursor for the next pagination batch
                            new_cursor = resp_obj.get('cursor', current_cursor)
                            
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
                            
                    elif response.status_code in (404, 410):
                        tqdm.write(f"AppID {appid} taken down (HTTP {response.status_code}). Marking as checked.")
                        api_call_succeeded = True
                        break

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
                    
            # Break pagination if network failed, no new reviews were found, or cursor didn't update
            if not page_success or page_reviews_count == 0 or new_cursor == current_cursor:
                break
                
            current_cursor = new_cursor
            time.sleep(1.0) # Avoid tripping rate limits between pages
            
        if api_call_succeeded:
            if not reviews_list:
                reviews_list = [{
                    'appid': appid,
                    'recommendationid': None,
                    'voted_up': None,
                    'review': None,
                    'playtime_at_review': None,
                    'playtime_forever': None,
                    'received_for_free': None,
                    'refunded': None,
                    'reviewer_gpu': None,
                    'reviewer_ram_mb': None,
                    'reviewer_vram_mb': None
                }]
            df_row = pd.DataFrame(reviews_list)
            df_row.to_csv(filepath, mode='a', header=not os.path.exists(filepath), index=False)
            
        time.sleep(2.0)

    print(f"\n[Issue 3] Reviews collection complete.\n")

# ==========================================
# ISSUE 4: Collect Player Hardware Baseline (HW Survey)
# ==========================================
def _parse_hw_size_gb(item_str, category_name):
    """Convert Steam Hardware Survey strings ('16 GB', '8192 MB', 'More than 64 GB') to numeric GB."""
    s = str(item_str).upper().replace(",", "")
    cat_upper = category_name.upper()
    if "OTHER" in s or "UNSPECIFIED" in s:
        return None

    tb_match = re.search(r"(\d+(?:\.\d+)?)\s*TB", s)
    gb_match = re.search(r"(\d+(?:\.\d+)?)\s*GB", s)
    mb_match = re.search(r"(\d+(?:\.\d+)?)\s*MB", s)

    val_gb = None
    if tb_match:
        val_gb = float(tb_match.group(1)) * 1024.0
    elif gb_match:
        val_gb = float(gb_match.group(1))
    elif mb_match:
        val_gb = round(float(mb_match.group(1)) / 1024.0, 2)

    if val_gb is not None:
        if "LESS THAN" in s:
            val_gb = max(0.5, val_gb * 0.5)
        elif "MORE THAN" in s or "ABOVE" in s:
            val_gb = val_gb + 16.0 if ("RAM" in cat_upper and "VRAM" not in cat_upper) else val_gb + 4.0
    return val_gb


def scrape_hardware_survey():
    filepath = 'data/raw/hardware_survey_lookup.csv'
    if os.path.exists(filepath):
        print("[Issue 4] Hardware Survey already scraped. Skipping.")
        return

    print("[Issue 4] Scraping Steam Hardware Survey...")
    url = "https://store.steampowered.com/hwsurvey/"
    session = get_steam_session()

    target_keywords = [
        "system ram",
        "vram",
        "video card description",
        "hard drive",
        "storage",
    ]

    try:
        response = session.get(url, params={"l": "english"}, timeout=20)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")
        main_stats = soup.find("div", id="main_stats")

        if not main_stats:
            raise ValueError("Could not find #main_stats container on the page.")

        records = []

        # Match any stats_row or stats_row_on inside #main_stats
        for row in main_stats.find_all("div", class_=re.compile(r"\bstats_row\b|\bstats_row_on\b")):
            cat_div = row.find("div", class_=re.compile(r"\bstats_col_left\b"))
            if not cat_div:
                continue

            category_name = " ".join(cat_div.get_text(strip=True).split())
            if not any(kw in category_name.lower() for kw in target_keywords):
                continue

            # Locate the matching details container by ID (e.g. cat3 -> cat3_details) or next sibling
            row_id = row.get("id", "")
            details_div = None
            if row_id:
                details_div = main_stats.find("div", id=f"{row_id}_details")
            if not details_div:
                details_div = row.find_next_sibling("div", class_=re.compile(r"\bstats_row_details\b"))

            detail_rows_added = 0
            if details_div:
                # Steam uses class="stats_col_mid data_row" inside stats_row_details
                items = details_div.find_all("div", class_=re.compile(r"\bstats_col_mid\b"))
                pcts = details_div.find_all("div", class_=re.compile(r"\bstats_col_right\b$"))
                chgs = details_div.find_all("div", class_=re.compile(r"\bstats_col_right2\b"))

                for idx, item_el in enumerate(items):
                    item_text = " ".join(item_el.get_text(strip=True).split())
                    if not item_text:
                        continue

                    pct_raw = pcts[idx].get_text(strip=True) if idx < len(pcts) else ""
                    chg_raw = chgs[idx].get_text(strip=True) if idx < len(chgs) else ""
                    pct_num = pd.to_numeric(pct_raw.replace("%", "").strip(), errors="coerce")

                    records.append({
                        "category": category_name,
                        "row_type": "detail",
                        "item": item_text,
                        "size_gb": _parse_hw_size_gb(item_text, category_name),
                        "percentage": pct_raw,
                        "share_pct": pct_num,
                        "change": chg_raw,
                    })
                    detail_rows_added += 1

            # Fallback to summary row ONLY if no detail rows were found for this category
            if detail_rows_added == 0:
                top_item = row.find("div", class_=re.compile(r"\bstats_col_mid\b"))
                top_pct = row.find("div", class_=re.compile(r"\bstats_col_right\b$"))
                top_chg = row.find("div", class_=re.compile(r"\bstats_col_right2\b"))
                item_text = top_item.get_text(strip=True) if top_item else ""
                pct_raw = top_pct.get_text(strip=True) if top_pct else ""
                pct_num = pd.to_numeric(pct_raw.replace("%", "").strip(), errors="coerce")

                records.append({
                    "category": category_name,
                    "row_type": "summary",
                    "item": item_text,
                    "size_gb": _parse_hw_size_gb(item_text, category_name),
                    "percentage": pct_raw,
                    "share_pct": pct_num,
                    "change": top_chg.get_text(strip=True) if top_chg else "",
                })

        if not records:
            raise ValueError("No matching hardware categories were parsed from #main_stats.")

        hw_df = pd.DataFrame(records)
        hw_df.to_csv(filepath, index=False)
        print(f"[Issue 4] Saved {len(hw_df)} rows across {hw_df['category'].nunique()} categories to {filepath}\n")
    except Exception as e:
        print(f"[Issue 4] Failed to fetch Hardware Survey: {e}")

# ==========================================
# PIPELINE EXECUTION
# ==========================================
if __name__ == "__main__":
    print("Starting Resumable Data Collection Pipeline...\n")
    
    target_appids = get_master_list()
    scrape_steam_appdetails(target_appids)
    scrape_steam_reviews(target_appids, steam_api_key=steam_key)
    scrape_hardware_survey()
    
    print("Pipeline Execution Complete!")