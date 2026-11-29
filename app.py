
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from voice_engine import create_voice
import os
import uuid
import requests
import logging
from datetime import datetime, timezone

app = Flask(__name__)
CORS(app)

logging.basicConfig(level=logging.INFO)

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# HOME
@app.get("/")
def home():
    return jsonify({
        "app": "AutoTube AI",
        "version": "1.1",
        "status": "running",
        "features": [
            "Pixabay Video Search",
            "Bengali AI Voice",
            "Video Generation Request"
        ]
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
        return jsonify({"error": "ভিডিওর বিষয় লিখুন"}), 400

    if len(topic) > 100:
        return jsonify({"error": "বিষয়টি ১০০ অক্ষরের মধ্যে লিখুন"}), 400

    api_key = os.environ.get("PIXABAY_API_KEY")

    if not api_key:
        return jsonify({"error": "Pixabay API Key পাওয়া যায়নি"}), 500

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

        response.raise_for_status()
        data = response.json()

        videos = []

        for item in data.get("hits", []):
            medium = item.get("videos", {}).get("medium", {})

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
        app.logger.exception("Pixabay search failed")
        return jsonify({"error": "Pixabay সংযোগ সমস্যা"}), 502


# BENGALI VOICE GENERATOR
@app.post("/test-voice")
def test_voice():
    data = request.get_json(silent=True) or {}

    text = data.get("text", "").strip()

    if not text:
        return jsonify({"error": "বাংলা লেখা দিন"}), 400

    if len(text) > 5000:
        return jsonify({"error": "লেখাটি ৫০০০ অক্ষরের মধ্যে রাখুন"}), 400

    filename = os.path.join(
        UPLOAD_FOLDER,
        f"{uuid.uuid4().hex}.mp3"
    )

    try:
        create_voice(
            text,
            filename,
            voice="bn-BD-PradeepNeural"
        )

        return jsonify({
            "status": "success",
            "message": "বাংলা ভয়েস তৈরি হয়েছে",
            "audio_url": f"/audio/{os.path.basename(filename)}"
        })

    except Exception:
        app.logger.exception("Voice generation failed")
        return jsonify({
            "error": "ভয়েস তৈরি করা যায়নি"
        }), 500


# PLAY / DOWNLOAD AUDIO
@app.get("/audio/<filename>")
def get_audio(filename):
    if not filename.endswith(".mp3"):
        return jsonify({"error": "Invalid audio file"}), 400

    safe_name = os.path.basename(filename)
    filepath = os.path.join(UPLOAD_FOLDER, safe_name)

    if not os.path.isfile(filepath):
        return jsonify({"error": "Audio পাওয়া যায়নি"}), 404

    return send_file(filepath, mimetype="audio/mpeg")


# VIDEO GENERATION REQUEST
@app.post("/generate")
def generate():
    data = request.get_json(silent=True) or {}
    topic = data.get("topic", "").strip()

    if not topic:
        return jsonify({"error": "ভিডিওর বিষয় লিখুন"}), 400

    return jsonify({
        "status": "accepted",
        "job_id": str(uuid.uuid4()),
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
        
