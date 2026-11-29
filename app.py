
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from voice_engine import create_voice
from video_engine import create_video, download_video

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


@app.get("/")
def home():
    return jsonify({
        "app": "AutoTube AI",
        "version": "2.0",
        "status": "running",
        "features": [
            "Pixabay Video Search",
            "Bengali AI Voice",
            "60 Second Video Generation"
        ]
    })


@app.get("/health")
def health():
    return jsonify({
        "status": "online",
        "time": datetime.now(timezone.utc).isoformat()
    })


# PIXABAY VIDEO SEARCH
def search_pixabay(topic):
    api_key = os.environ.get("PIXABAY_API_KEY")

    if not api_key:
        raise RuntimeError("Pixabay API Key পাওয়া যায়নি")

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
        video_data = item.get("videos", {})
        video = video_data.get("medium") or video_data.get("small")

        if video and video.get("url"):
            videos.append({
                "title": item.get("tags", ""),
                "url": video["url"],
                "page_url": item.get("pageURL", "")
            })

    return videos


@app.get("/search-videos")
def search_videos():
    topic = request.args.get("q", "").strip()

    if not topic:
        return jsonify({"error": "ভিডিওর বিষয় লিখুন"}), 400

    try:
        videos = search_pixabay(topic)

        return jsonify({
            "status": "success",
            "topic": topic,
            "total": len(videos),
            "videos": videos
        })

    except Exception:
        app.logger.exception("Pixabay search failed")
        return jsonify({"error": "ভিডিও খুঁজে পাওয়া যায়নি"}), 500


# BENGALI VOICE
@app.post("/test-voice")
def test_voice():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()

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
            "audio_url": f"/audio/{os.path.basename(filename)}"
        })

    except Exception:
        app.logger.exception("Voice generation failed")
        return jsonify({"error": "ভয়েস তৈরি করা যায়নি"}), 500


# AUDIO FILE
@app.get("/audio/<filename>")
def get_audio(filename):
    if not filename.endswith(".mp3"):
        return jsonify({"error": "Invalid audio file"}), 400

    filepath = os.path.join(
        UPLOAD_FOLDER,
        os.path.basename(filename)
    )

    if not os.path.isfile(filepath):
        return jsonify({"error": "Audio পাওয়া যায়নি"}), 404

    return send_file(filepath, mimetype="audio/mpeg")


# GENERATE DOCUMENTARY VIDEO
@app.post("/generate")
def generate():
    data = request.get_json(silent=True) or {}

    topic = (data.get("topic") or "").strip()
    script = (data.get("script") or "").strip()

    if not topic or not script:
        return jsonify({
            "error": "ভিডিওর বিষয় ও বাংলা স্ক্রিপ্ট লিখুন"
        }), 400

    if len(topic) > 100 or len(script) > 5000:
        return jsonify({
            "error": "বিষয় বা স্ক্রিপ্টের দৈর্ঘ্য সীমা ছাড়িয়েছে"
        }), 400

    voice_file = None
    video_file = None

    try:
        # Find Pixabay video
        videos = search_pixabay(topic)

        if not videos:
            return jsonify({
                "error": "এই বিষয়ে Pixabay ভিডিও পাওয়া যায়নি"
            }), 404

        # Download one video clip
        video_file = download_video(videos[0]["url"])

        # Generate Bengali voice
        voice_file = os.path.join(
            UPLOAD_FOLDER,
            f"{uuid.uuid4().hex}.mp3"
        )

        create_voice(
            script,
            voice_file,
            voice="bn-BD-PradeepNeural"
        )

        # Create final video
        output_file = create_video(
            topic,
            script,
            voice_file,
            [video_file]
        )

        return jsonify({
            "status": "success",
            "message": "ভিডিও তৈরি হয়েছে",
            "topic": topic,
            "duration": 60,
            "video_url": f"/video/{os.path.basename(output_file)}"
        })

    except Exception:
        app.logger.exception("Video generation failed")

        return jsonify({
            "error": "ভিডিও তৈরি করা যায়নি। Render Logs দেখুন।"
        }), 500

    finally:
        for file_path in [voice_file, video_file]:
            if file_path and os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except OSError:
                    pass


# VIDEO VIEW / DOWNLOAD
@app.get("/video/<filename>")
def get_video(filename):
    if not filename.endswith(".mp4"):
        return jsonify({"error": "Invalid video file"}), 400

    filepath = os.path.join(
        UPLOAD_FOLDER,
        os.path.basename(filename)
    )

    if not os.path.isfile(filepath):
        return jsonify({"error": "ভিডিও পাওয়া যায়নি"}), 404

    return send_file(
        filepath,
        mimetype="video/mp4",
        as_attachment=True,
        download_name="AutoTubeAI.mp4"
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
