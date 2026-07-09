"""
monitor.py

Checks PAGASA's live Tropical Cyclone Bulletin page. If any Davao Region
area is mentioned as an affected area, downloads the bulletin PDF into
docs/davao_bulletins/ and updates docs/manifest.json, which the website
(docs/index.html) reads to display the list.

Run manually:
    pip install requests beautifulsoup4
    python monitor.py

Run automatically: see .github/workflows/monitor.yml
"""

import os
import re
import json
import hashlib
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup

BULLETIN_PAGE = "https://www.pagasa.dost.gov.ph/tropical-cyclone/severe-weather-bulletin"

DOCS_DIR = "docs"
OUT_DIR = os.path.join(DOCS_DIR, "davao_bulletins")
MANIFEST_FILE = os.path.join(DOCS_DIR, "manifest.json")

DAVAO_KEYWORDS = [
    "davao region",
    "davao del norte",
    "davao del sur",
    "davao de oro",
    "davao oriental",
    "davao occidental",
    "davao city",
    "compostela valley",
]

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; DavaoBulletinMonitor/1.0)"}


def load_manifest():
    if os.path.exists(MANIFEST_FILE):
        with open(MANIFEST_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"last_checked": None, "bulletins": []}


def save_manifest(manifest):
    os.makedirs(DOCS_DIR, exist_ok=True)
    manifest["last_checked"] = datetime.now(timezone.utc).isoformat()
    with open(MANIFEST_FILE, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)


def fetch_bulletin_page():
    resp = requests.get(BULLETIN_PAGE, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    return resp.text


def mentions_davao(text: str) -> list:
    text_lower = text.lower()
    return [kw for kw in DAVAO_KEYWORDS if kw in text_lower]


def find_pdf_links(html: str, page_text: str):
    soup = BeautifulSoup(html, "html.parser")
    links = set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.lower().endswith(".pdf") and "bulletin" in href.lower():
            links.add(href)
    for match in re.findall(r"https?://\S+\.pdf", page_text):
        links.add(match)
    return list(links)


def already_downloaded(manifest, url):
    return any(b["source_url"] == url for b in manifest["bulletins"])


def download_pdf(url, manifest, keywords):
    if already_downloaded(manifest, url):
        print(f"Already have: {url}")
        return

    resp = requests.get(url, headers=HEADERS, timeout=60)
    resp.raise_for_status()

    os.makedirs(OUT_DIR, exist_ok=True)
    filename = url.split("/")[-1].split("?")[0]
    filepath = os.path.join(OUT_DIR, filename)

    with open(filepath, "wb") as f:
        f.write(resp.content)

    checksum = hashlib.sha256(resp.content).hexdigest()[:12]
    manifest["bulletins"].insert(0, {
        "source_url": url,
        "local_file": f"davao_bulletins/{filename}",
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "matched_keywords": keywords,
        "sha256_prefix": checksum,
    })
    print(f"Downloaded (Davao mentioned): {filepath}")


def main():
    manifest = load_manifest()

    html = fetch_bulletin_page()
    soup = BeautifulSoup(html, "html.parser")
    page_text = soup.get_text(separator="\n")

    found_keywords = mentions_davao(page_text)

    if not found_keywords:
        print("No Davao Region areas mentioned right now. Skipping download.")
        save_manifest(manifest)
        return

    print(f"Davao Region mentioned via: {found_keywords}")

    pdf_links = find_pdf_links(html, page_text)
    if not pdf_links:
        print("Davao mentioned, but no PDF link found on the page.")
        save_manifest(manifest)
        return

    for link in pdf_links:
        try:
            download_pdf(link, manifest, found_keywords)
        except requests.RequestException as e:
            print(f"Failed to download {link}: {e}")

    save_manifest(manifest)


if __name__ == "__main__":
    main()
