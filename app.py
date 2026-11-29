
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from voice_engine import create_voice
from video_engine import create_video, download_video

import os
import uuid
import requests
import logging
import threading
import traceback
from datetime import datetime, timezone

app = Flask(__name__)
CORS(app)

logging.basicConfig(level=logging.INFO)

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

jobs = {}
jobs_lock = threading.Lock()


@app.get("/")
def home():
    return jsonify({
        "app": "AutoTube AI",
        "version": "3.0",
        "status": "running",
        "features": [
            "Pixabay Video Search",
            "Bengali AI Voice",
            "Background Video Generation",
            "Job Status Tracking"
        ]
    })


@app.get("/health")
def health():
    return jsonify({
        "status": "online",
        "time": datetime.now(timezone.utc).isoformat()
    })


def search_pixabay(topic):
    api_key = os.environ.get("PIXABAY_API_KEY")

    if not api_key:
        raise RuntimeError("PIXABAY_API_KEY পাওয়া যায়নি")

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
        return jsonify({"error": "বিষয় লিখুন"}), 400

    try:
        videos = search_pixabay(topic)

        return jsonify({
            "status": "success",
            "total": len(videos),
            "videos": videos
        })

    except Exception as error:
        app.logger.exception("Pixabay search failed")
        return jsonify({"error": str(error)}), 500


@app.post("/test-voice")
def test_voice():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()

    if not text:
        return jsonify({"error": "বাংলা লেখা দিন"}), 400

    if len(text) > 5000:
        return jsonify({"error": "লেখা ৫০০০ অক্ষরের মধ্যে রাখুন"}), 400

    filename = os.path.join(
        UPLOAD_FOLDER,
        f"{uuid.uuid4().hex}.mp3"
    )

    try:
        create_voice(text, filename)

        return jsonify({
            "status": "success",
            "audio_url": f"/audio/{os.path.basename(filename)}"
        })

    except Exception as error:
        app.logger.exception("Voice generation failed")
        return jsonify({"error": str(error)}), 500


@app.get("/audio/<filename>")
def get_audio(filename):
    filepath = os.path.join(
        UPLOAD_FOLDER,
        os.path.basename(filename)
    )

    if not filename.endswith(".mp3") or not os.path.isfile(filepath):
        return jsonify({"error": "Audio পাওয়া যায়নি"}), 404

    return send_file(filepath, mimetype="audio/mpeg")


def generate_video_job(job_id, topic, script):
    voice_file = None
    source_video = None

    try:
        with jobs_lock:
            jobs[job_id]["status"] = "processing"
            jobs[job_id]["message"] = "Pixabay থেকে ভিডিও খোঁজা হচ্ছে"

        videos = search_pixabay(topic)

        if not videos:
            raise RuntimeError("Pixabay-তে ভিডিও পাওয়া যায়নি")

        with jobs_lock:
            jobs[job_id]["message"] = "ভিডিও ডাউনলোড হচ্ছে"

        source_video = download_video(videos[0]["url"])

        with jobs_lock:
            jobs[job_id]["message"] = "বাংলা ভয়েস তৈরি হচ্ছে"

        voice_file = os.path.join(
            UPLOAD_FOLDER,
            f"{uuid.uuid4().hex}.mp3"
        )

        create_voice(
            script,
            voice_file,
            voice="bn-BD-PradeepNeural"
        )

        with jobs_lock:
            jobs[job_id]["message"] = "FFmpeg ভিডিও তৈরি করছে"

        output_file = create_video(
            topic,
            script,
            voice_file,
            [source_video]
        )

        with jobs_lock:
            jobs[job_id]["status"] = "completed"
            jobs[job_id]["message"] = "ভিডিও তৈরি হয়েছে"
            jobs[job_id]["video_url"] = (
                f"/video/{os.path.basename(output_file)}"
            )

    except Exception as error:
        app.logger.error(
            "Video job failed:\n%s",
            traceback.format_exc()
        )

        with jobs_lock:
            jobs[job_id]["status"] = "failed"
            jobs[job_id]["message"] = "ভিডিও তৈরি করা যায়নি"
            jobs[job_id]["error"] = str(error)

    finally:
        for path in [voice_file, source_video]:
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass


@app.post("/generate")
def generate():
    data = request.get_json(silent=True) or {}

    topic = (data.get("topic") or "").strip()
    script = (data.get("script") or "").strip()

    if not topic or not script:
        return jsonify({
            "error": "বিষয় ও বাংলা স্ক্রিপ্ট লিখুন"
        }), 400

    if len(topic) > 100 or len(script) > 5000:
        return jsonify({
            "error": "বিষয় বা স্ক্রিপ্ট অনেক বড়"
        }), 400

    job_id = uuid.uuid4().hex

    with jobs_lock:
        jobs[job_id] = {
            "status": "queued",
            "message": "কাজ শুরু হওয়ার অপেক্ষায়"
        }

    thread = threading.Thread(
        target=generate_video_job,
        args=(job_id, topic, script),
        daemon=True
    )
    thread.start()

    return jsonify({
        "status": "accepted",
        "job_id": job_id,
        "message": "ভিডিও তৈরির কাজ শুরু হয়েছে"
    }), 202


@app.get("/job/<job_id>")
def job_status(job_id):
    with jobs_lock:
        job = jobs.get(job_id)

        if not job:
            return jsonify({
                "error": "Job পাওয়া যায়নি"
            }), 404

        return jsonify({
            "job_id": job_id,
            **job
        })


@app.get("/video/<filename>")
def get_video(filename):
    filepath = os.path.join(
        UPLOAD_FOLDER,
        os.path.basename(filename)
    )

    if not filename.endswith(".mp4") or not os.path.isfile(filepath):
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
