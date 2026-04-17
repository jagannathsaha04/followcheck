"""
instagram_not_following_back.py
--------------------------------
Finds Instagram accounts you follow that don't follow you back.
Uses your existing Brave browser session — no password needed.

Requirements:
    pip install requests browser-cookie3 tqdm

Usage:
    1. Log into Instagram in Brave browser
    2. Run: python instagram_not_following_back.py
    3. Enter your Instagram username when prompted
    4. Results saved to: not_following_back.csv
"""

import time
import csv
import sys
import json
import random
import requests
import browser_cookie3
from tqdm import tqdm

# ──────────────────────────────────────────────
# CONFIGURATION
# ──────────────────────────────────────────────

# Delay range (seconds) between paginated API requests — keeps you rate-limit safe
REQUEST_DELAY_MIN = 1.5
REQUEST_DELAY_MAX = 3.0

# How many times to retry a failed request before giving up
MAX_RETRIES = 3

# Retry wait (seconds) on failure
RETRY_DELAY = 5

# Instagram private API base URL
BASE_URL = "https://i.instagram.com/api/v1"

# Mobile User-Agent — Instagram's private API is more stable with this
MOBILE_USER_AGENT = (
    "Instagram 269.0.0.18.75 Android (26/8.0.0; 480dpi; 1080x1920; "
    "OnePlus; 6T Dev; devitron; qcom; en_US; 314665256)"
)

OUTPUT_FILE = "not_following_back.csv"


# ──────────────────────────────────────────────
# STEP 1 — LOAD COOKIES FROM BRAVE
# ──────────────────────────────────────────────

def load_brave_cookies() -> dict:
    """
    Extract Instagram cookies from Brave browser on Windows.
    Returns a dict of {name: value} for all instagram.com cookies.
    Falls back to manual input if admin access is needed.
    Raises SystemExit with a clear message if sessionid is missing.
    """
    print("[*] Loading Instagram cookies from Brave browser...")

    try:
        # browser_cookie3 supports Brave on Windows via the 'brave' keyword
        cookie_jar = browser_cookie3.brave(domain_name=".instagram.com")
        cookies = {c.name: c.value for c in cookie_jar}
    except Exception as e:
        print(f"\n[!] Could not read Brave cookies automatically: {e}")
        print("    Falling back to manual session ID input...")
        cookies = {}

    if "sessionid" not in cookies:
        print("\n[*] sessionid cookie not found in Brave.")
        print("    You can provide it manually:")
        print("    1. Open Brave and go to instagram.com")
        print("    2. Press F12 to open Developer Tools")
        print("    3. Go to Application → Cookies → instagram.com")
        print("    4. Find the 'sessionid' cookie and copy its value")
        
        sessionid = input("\nEnter your sessionid cookie value: ").strip()
        if not sessionid:
            print("[ERROR] sessionid cannot be empty.")
            sys.exit(1)
        
        # Create a minimal cookies dict with just sessionid
        # This is the minimum needed for Instagram API authentication
        cookies = {
            "sessionid": sessionid,
            "csrftoken": "dummy"  # Will be replaced if we get a real one
        }

    print(f"[+] Cookies loaded. sessionid found: {cookies['sessionid'][:8]}...")
    return cookies


# ──────────────────────────────────────────────
# STEP 2 — BUILD SESSION WITH PROPER HEADERS
# ──────────────────────────────────────────────

def build_session(cookies: dict) -> requests.Session:
    """
    Create a requests.Session pre-loaded with Instagram cookies and headers.
    """
    session = requests.Session()

    # Build cookie string for the header
    cookie_header = "; ".join(f"{k}={v}" for k, v in cookies.items())

    # CSRF token comes from the 'csrftoken' cookie
    csrf_token = cookies.get("csrftoken", "")

    session.headers.update({
        "User-Agent": MOBILE_USER_AGENT,
        "X-CSRFToken": csrf_token,
        "X-IG-App-ID": "936619743392459",   # Instagram Android app ID (public)
        "X-IG-Capabilities": "3brTvwE=",
        "X-IG-Connection-Type": "WIFI",
        "X-Instagram-AJAX": "1",
        "Accept": "*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate",
        "Cookie": cookie_header,
        "Referer": "https://www.instagram.com/",
        "Origin": "https://www.instagram.com",
    })

    return session


# ──────────────────────────────────────────────
# STEP 3 — GET USER ID FROM USERNAME
# ──────────────────────────────────────────────

def get_user_id(session: requests.Session, username: str) -> str:
    """
    Resolves an Instagram username to its numeric user_id.
    Uses the /users/{username}/usernameinfo/ endpoint.
    """
    print(f"[*] Fetching user ID for @{username}...")

    url = f"{BASE_URL}/users/{username}/usernameinfo/"
    response = make_request(session, url)

    data = response.json()

    if "user" not in data:
        print(f"\n[ERROR] Could not find user '{username}'.")
        print(f"       Response: {json.dumps(data, indent=2)}")
        sys.exit(1)

    user_id = data["user"]["pk"]
    print(f"[+] User ID: {user_id}")
    return str(user_id)


# ──────────────────────────────────────────────
# STEP 4 — GENERIC REQUEST WITH RETRY
# ──────────────────────────────────────────────

def make_request(
    session: requests.Session,
    url: str,
    params: dict = None,
    retries: int = MAX_RETRIES
) -> requests.Response:
    """
    Make a GET request with retry logic on failure.
    Raises SystemExit if all retries are exhausted.
    """
    for attempt in range(1, retries + 1):
        try:
            response = session.get(url, params=params, timeout=15)

            if response.status_code == 200:
                return response

            elif response.status_code == 429:
                wait = RETRY_DELAY * attempt
                print(f"\n[!] Rate limited (429). Waiting {wait}s before retry {attempt}/{retries}...")
                time.sleep(wait)

            elif response.status_code == 401:
                print("\n[ERROR] 401 Unauthorized — your session has expired.")
                print("       Log into Instagram in Brave again, then re-run.")
                sys.exit(1)

            elif response.status_code == 400:
                print(f"\n[ERROR] 400 Bad Request at {url}")
                print(f"       Response: {response.text[:300]}")
                sys.exit(1)

            else:
                wait = RETRY_DELAY
                print(f"\n[!] HTTP {response.status_code} from {url}. "
                      f"Retrying ({attempt}/{retries}) in {wait}s...")
                time.sleep(wait)

        except requests.exceptions.RequestException as e:
            wait = RETRY_DELAY * attempt
            print(f"\n[!] Request error: {e}. Retrying ({attempt}/{retries}) in {wait}s...")
            time.sleep(wait)

    print(f"\n[ERROR] All {retries} retries failed for URL: {url}")
    sys.exit(1)


# ──────────────────────────────────────────────
# STEP 5 — PAGINATED FETCH OF FOLLOWERS / FOLLOWING
# ──────────────────────────────────────────────

def fetch_user_list(
    session: requests.Session,
    user_id: str,
    list_type: str   # "followers" or "following"
) -> list[dict]:
    """
    Fetches all users from a paginated Instagram friendships endpoint.

    list_type: "followers" or "following"
    Returns a list of dicts: [{"username": ..., "pk": ...}, ...]
    """
    assert list_type in ("followers", "following"), "list_type must be 'followers' or 'following'"

    url = f"{BASE_URL}/friendships/{user_id}/{list_type}/"
    all_users = []
    max_id = None
    page = 0

    print(f"\n[*] Fetching {list_type}...")

    # We use tqdm with an unknown total (we'll update as we go)
    with tqdm(desc=f"  Pages ({list_type})", unit=" page") as pbar:
        while True:
            page += 1
            params = {"count": 200}   # max per page Instagram allows
            if max_id:
                params["max_id"] = max_id

            response = make_request(session, url, params=params)
            data = response.json()

            users = data.get("users", [])
            all_users.extend(users)
            pbar.update(1)
            pbar.set_postfix({"total": len(all_users)})

            # Check for next page
            next_max_id = data.get("next_max_id")
            if not next_max_id:
                break  # no more pages

            max_id = next_max_id

            # Polite delay between requests
            delay = random.uniform(REQUEST_DELAY_MIN, REQUEST_DELAY_MAX)
            time.sleep(delay)

    print(f"[+] Done. Total {list_type}: {len(all_users)}")
    return all_users


# ──────────────────────────────────────────────
# STEP 6 — COMPARE AND FIND NON-FOLLOWERS
# ──────────────────────────────────────────────

def find_not_following_back(
    followers: list[dict],
    following: list[dict]
) -> list[dict]:
    """
    Returns detailed user info for accounts you follow
    but who don't follow you back.
    """

    follower_usernames = {u["username"] for u in followers}

    not_following_back = []

    for user in following:
        if user["username"] not in follower_usernames:
            not_following_back.append({
                "username": user.get("username", ""),
                "full_name": user.get("full_name", ""),
                "follower_count": user.get("follower_count", None),
                "following_count": user.get("following_count", None),
            })

    return sorted(not_following_back, key=lambda x: x["username"])
    """
    Returns usernames you follow but who don't follow you back.
    """


# ──────────────────────────────────────────────
# STEP 7 — SAVE TO CSV
# ──────────────────────────────────────────────

def save_to_csv(users: list[dict], filepath: str) -> None:
    """
    Saves detailed user data to CSV.
    """

    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)

        # Header
        writer.writerow([
            "username",
            "full_name",
            "follower_count",
            "following_count"
        ])

        for user in users:
            writer.writerow([
                user["username"],
                user["full_name"],
                user["follower_count"],
                user["following_count"],
            ])

    print(f"\n[+] Results saved to: {filepath}")


# ──────────────────────────────────────────────
# MAIN
# ──────────────────────────────────────────────

def main():
    print("=" * 55)
    print("  Instagram — Not Following Back Finder")
    print("=" * 55)

    # Get username from user
    username = input("\nEnter your Instagram username (without @): ").strip()
    if not username:
        print("[ERROR] Username cannot be empty.")
        sys.exit(1)

    # 1. Load cookies from Brave
    cookies = load_brave_cookies()

    # 2. Build authenticated session
    session = build_session(cookies)

    # 3. Resolve username → user_id
    user_id = get_user_id(session, username)

    # 4. Fetch followers
    followers = fetch_user_list(session, user_id, "followers")

    # Brief pause between the two big fetches
    time.sleep(random.uniform(2.0, 4.0))

    # 5. Fetch following
    following = fetch_user_list(session, user_id, "following")

    # 6. Compare
    not_following_back = find_not_following_back(followers, following)

    # 7. Print summary
    print("\n" + "=" * 55)
    print(f"  Total followers  : {len(followers)}")
    print(f"  Total following  : {len(following)}")
    print(f"  Not following back: {len(not_following_back)}")
    print("=" * 55)

    if not_following_back:
        print("\nAccounts you follow that don't follow back:")
        for user in not_following_back:
            print(f"  - {user['username']} ({user['full_name']})")

    # 8. Save to CSV
    save_to_csv(not_following_back, OUTPUT_FILE)

    print("\n[✓] Done!")


if __name__ == "__main__":
    main()
