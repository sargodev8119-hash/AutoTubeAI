
import requests
import re
import time
import threading

API_URL = "https://bn.wikipedia.org/w/api.php"

HEADERS = {
    "User-Agent": "AutoTubeAI/1.0 (educational video project)"
}

# একই Topic বারবার সার্চ না করার জন্য Cache
CACHE = {}
CACHE_LOCK = threading.Lock()
CACHE_DURATION = 6 * 60 * 60


def search_information(topic):
    topic = topic.strip()

    if not topic:
        raise ValueError("Topic খালি রাখা যাবে না")

    cache_key = topic.casefold()

    with CACHE_LOCK:
        cached = CACHE.get(cache_key)

        if cached and time.time() - cached["time"] < CACHE_DURATION:
            return cached["articles"]

    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": topic,
        "gsrlimit": 5,
        "prop": "extracts",
        "explaintext": 1,
        "exchars": 6000,
        "format": "json"
    }

    session = requests.Session()

    for attempt in range(2):
        try:
            response = session.get(
                API_URL,
                params=params,
                headers=HEADERS,
                timeout=30
            )

            if response.status_code == 429:
                if attempt == 0:
                    retry_after = response.headers.get(
                        "Retry-After", "5"
                    )

                    try:
                        wait = min(int(retry_after), 15)
                    except ValueError:
                        wait = 5

                    time.sleep(max(wait, 2))
                    continue

                raise RuntimeError(
                    "Wikipedia সাময়িকভাবে বেশি Request সীমিত করেছে। "
                    "কিছুক্ষণ পরে আবার চেষ্টা করুন।"
                )

            response.raise_for_status()
            data = response.json()

            pages = data.get(
                "query", {}
            ).get("pages", {})

            articles = []

            ordered_pages = sorted(
                pages.values(),
                key=lambda page: page.get("index", 999)
            )

            for page in ordered_pages:
                extract = page.get("extract", "").strip()

                if len(extract) < 150:
                    continue

                articles.append({
                    "title": page.get("title", ""),
                    "text": extract[:6000],
                    "url": (
                        "https://bn.wikipedia.org/?curid="
                        + str(page.get("pageid"))
                    )
                })

            if articles:
                with CACHE_LOCK:
                    CACHE[cache_key] = {
                        "time": time.time(),
                        "articles": articles
                    }

            return articles

        except requests.RequestException as error:
            if attempt == 1:
                raise RuntimeError(
                    "তথ্য সংগ্রহে সংযোগ সমস্যা হয়েছে: "
                    + str(error)
                )

            time.sleep(3)

    return []


def create_script(topic):
    articles = search_information(topic)

    if not articles:
        return {
            "success": False,
            "message": "এই Topic-এর নির্ভরযোগ্য তথ্য পাওয়া যায়নি",
            "script": "",
            "sources": []
        }

    paragraphs = []

    for article in articles:
        parts = re.split(
            r"(?<=[।!?])\s+|\n+",
            article["text"]
        )

        for part in parts:
            part = part.strip()

            if len(part) > 35:
                paragraphs.append(part)

    unique_paragraphs = list(
        dict.fromkeys(paragraphs)
    )

    selected = unique_paragraphs[:14]

    if not selected:
        return {
            "success": False,
            "message": "যথেষ্ট তথ্য পাওয়া যায়নি",
            "script": "",
            "sources": []
        }

    script_parts = [
        f"আজকের ভিডিওতে আমরা জানব {topic} সম্পর্কে।",
        "এই বিষয়টি নিয়ে রয়েছে অনেক গুরুত্বপূর্ণ তথ্য।",
        "চলুন, বিষয়টি সহজভাবে জেনে নেওয়া যাক।"
    ]

    script_parts.extend(selected)

    script_parts.append(
        "আজকের আলোচনা থেকে আমরা বিষয়টি সম্পর্কে "
        "কিছু গুরুত্বপূর্ণ তথ্য জানতে পারলাম।"
    )

    return {
        "success": True,
        "script": " ".join(script_parts),
        "sources": [
            {
                "title": article["title"],
                "url": article["url"]
            }
            for article in articles
        ]
    }
