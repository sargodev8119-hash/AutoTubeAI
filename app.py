
from flask import Flask, request, jsonify
from flask_cors import CORS
import os
import uuid
import requests
from datetime import datetime, timezone

app = Flask(__name__)
CORS(app)

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# HOME
@app.get("/")
def home():
    return jsonify({
        "app": "AutoTube AI",
        "version": "1.0",
        "status": "running",
        "message": "Welcome to AutoTube AI"
    })


# HEALTH CHECK
@app.get("/health")
def health():
    return jsonify({
        "status": "online",
        "time": datetime.now(timezone.utc).isoformat()
    })


# PIXABAY VIDEO SEARCH
@app.get("/search-videos")
def search_videos():

    topic = request.args.get("q", "").strip()

    if not topic:
        return jsonify({
            "error": "ভিডিওর বিষয় লিখুন"
        }), 400

    if len(topic) > 100:
        return jsonify({
            "error": "বিষয়টি ১০০ অক্ষরের মধ্যে লিখুন"
        }), 400

    api_key = os.environ.get("PIXABAY_API_KEY")

    if not api_key:
        return jsonify({
            "error": "Pixabay API Key পাওয়া যায়নি"
        }), 500

    try:
        response = requests.get(
            "https://pixabay.com/api/videos/",
            params={
                "key": api_key,
                "q": topic,
                "per_page": 5,
                "safesearch": "true"
            },
            timeout=30
        )

        if response.status_code != 200:
            return jsonify({
                "error": "Pixabay API request failed",
                "status_code": response.status_code
            }), 502

        data = response.json()
        videos = []

        for item in data.get("hits", []):
            video_data = item.get("videos", {})
            medium = video_data.get("medium", {})

            videos.append({
                "id": item.get("id"),
                "title": item.get("tags"),
                "duration": item.get("duration"),
                "page_url": item.get("pageURL"),
                "video_url": medium.get("url")
            })

        return jsonify({
            "status": "success",
            "topic": topic,
            "total": data.get("totalHits", 0),
            "videos": videos
        })

    except requests.RequestException:
        return jsonify({
            "error": "Pixabay-এর সঙ্গে সংযোগ করা যায়নি"
        }), 502

    except ValueError:
        return jsonify({
            "error": "Pixabay থেকে ভুল তথ্য পাওয়া গেছে"
        }), 502


# VIDEO GENERATION REQUEST
@app.post("/generate")
def generate():

    data = request.get_json(silent=True) or {}
    topic = data.get("topic", "").strip()

    if not topic:
        return jsonify({
            "error": "ভিডিওর বিষয় লিখুন"
        }), 400

    job_id = str(uuid.uuid4())

    return jsonify({
        "status": "accepted",
        "job_id": job_id,
        "topic": topic,
        "style": "documentary",
        "language": "bn",
        "duration": 60,
        "message": "Video generation request received"
    }), 202


# SERVER START
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
