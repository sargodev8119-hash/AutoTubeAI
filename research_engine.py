
import requests
import re

API_URL = "https://bn.wikipedia.org/w/api.php"

HEADERS = {
    "User-Agent": "AutoTubeAI/1.0 (educational video project)"
}


def search_information(topic):
    if not topic or not topic.strip():
        raise ValueError("Topic খালি রাখা যাবে না")

    params = {
        "action": "query",
        "list": "search",
        "srsearch": topic.strip(),
        "srlimit": 5,
        "format": "json"
    }

    response = requests.get(
        API_URL,
        params=params,
        headers=HEADERS,
        timeout=25
    )
    response.raise_for_status()

    results = response.json().get(
        "query", {}
    ).get("search", [])

    if not results:
        return []

    articles = []

    for item in results[:3]:
        page_id = item.get("pageid")

        detail_params = {
            "action": "query",
            "pageids": page_id,
            "prop": "extracts",
            "explaintext": 1,
            "format": "json"
        }

        detail = requests.get(
            API_URL,
            params=detail_params,
            headers=HEADERS,
            timeout=25
        )
        detail.raise_for_status()

        pages = detail.json().get(
            "query", {}
        ).get("pages", {})

        page = pages.get(str(page_id), {})
        extract = page.get("extract", "").strip()

        extract = re.sub(
            r"\n{2,}",
            "\n",
            extract
        )

        if len(extract) > 150:
            articles.append({
                "title": item.get("title", ""),
                "text": extract[:5000],
                "url": (
                    "https://bn.wikipedia.org/?curid="
                    + str(page_id)
                )
            })

    return articles


def create_script(topic):
    articles = search_information(topic)

    if not articles:
        return {
            "success": False,
            "message": "বিশ্বস্ত বাংলা তথ্যসূত্র পাওয়া যায়নি",
            "script": "",
            "sources": []
        }

    paragraphs = []

    for article in articles:
        text = article["text"]

        parts = re.split(
            r"(?<=[।!?])\s+|\n+",
            text
        )

        for part in parts:
            part = part.strip()

            if len(part) > 35:
                paragraphs.append(part)

    # একই তথ্য পুনরাবৃত্তি বাদ
    unique_paragraphs = list(dict.fromkeys(paragraphs))

    selected = unique_paragraphs[:12]

    if not selected:
        raise RuntimeError(
            "তথ্য পাওয়া গেলেও স্ক্রিপ্ট তৈরি করা যায়নি"
        )

    script_parts = [
        f"আজকের ভিডিওতে আমরা জানব {topic} সম্পর্কে।",
        "চলুন, বিষয়টি সহজভাবে জেনে নেওয়া যাক।"
    ]

    script_parts.extend(selected)

    script_parts.append(
        "এই ছিল আজকের তথ্যভিত্তিক আলোচনা। "
        "আরও নতুন বিষয় জানতে আমাদের সঙ্গে থাকুন।"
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
  
