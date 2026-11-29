
import os
import uuid
import threading
import traceback
import requests

from flask import Flask, request, jsonify, send_file
from flask_cors import CORS

from voice_engine import create_voice
from video_engine import create_video, download_video

app = Flask(__name__)
CORS(app)

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "")
MAX_CLIP_SIZE = 20 * 1024 * 1024

jobs = {}
jobs_lock = threading.Lock()


@app.get("/")
def home():
    return jsonify({
        "app": "AutoTube AI",
        "version": "3.0",
        "status": "running",
        "features": [
            "Multiple scenes",
            "Modern infographic",
            "Bengali voice",
            "60 second video"
        ]
    })


@app.get("/health")
def health():
    return jsonify({"status": "Online"})


def search_pixabay(topic):
    if not PIXABAY_API_KEY:
        raise RuntimeError("PIXABAY_API_KEY সেট করা নেই")

    response = requests.get(
        "https://pixabay.com/api/videos/",
        params={
            "key": PIXABAY_API_KEY,
            "q": topic,
            "per_page": 20,
            "safesearch": "true"
        },
        timeout=30
    )

    response.raise_for_status()
    data = response.json()

    videos = []

    for item in data.get("hits", []):
        variants = item.get("videos", {})

        for quality in ["tiny", "small", "medium"]:
            candidate = variants.get(quality)

            if not candidate or not candidate.get("url"):
                continue

            size = candidate.get("size")

            if size and size > MAX_CLIP_SIZE:
                continue

            videos.append({
                "url": candidate["url"],
                "size": size,
                "quality": quality
            })
            break

    return videos


@app.post("/search-videos")
def search_videos():
    data = request.get_json(silent=True) or {}
    topic = (data.get("topic") or "").strip()

    if not topic:
        return jsonify({"error": "Topic দিন"}), 400

    try:
        videos = search_pixabay(topic)
        return jsonify({"videos": videos})
    except Exception as error:
        return jsonify({"error": str(error)}), 500


@app.post("/test-voice")
def test_voice():
    data = request.get_json(silent=True) or {}
    script = (data.get("script") or "").strip()

    if not script:
        return jsonify({"error": "Script দিন"}), 400

    filename = os.path.join(
        UPLOAD_FOLDER,
        f"{uuid.uuid4().hex}.mp3"
    )

    try:
        create_voice(script, filename)
        return jsonify({
            "success": True,
            "audio_url": f"/audio/{os.path.basename(filename)}"
        })
    except Exception as error:
        return jsonify({"error": str(error)}), 500


@app.get("/audio/<filename>")
def get_audio(filename):
    path = os.path.join(UPLOAD_FOLDER, filename)

    if not os.path.isfile(path):
        return jsonify({"error": "Audio পাওয়া যায়নি"}), 404

    return send_file(path, mimetype="audio/mpeg")


def generate_video_job(job_id, topic, script):
    voice_file = None
    source_videos = []
    output_file = None

    try:
        with jobs_lock:
            jobs[job_id]["status"] = "processing"
            jobs[job_id]["message"] = "Pixabay থেকে Scene খোঁজা হচ্ছে"

        videos = search_pixabay(topic)

        if not videos:
            raise RuntimeError(
                "এই Topic-এর জন্য ছোট ভিডিও পাওয়া যায়নি"
            )

        selected = videos[:4]

        with jobs_lock:
            jobs[job_id]["message"] = (
                f"{len(selected)}টি Scene ডাউনলোড হচ্ছে"
            )

        for index, video in enumerate(selected):
            try:
                path = download_video(video["url"])
                source_videos.append(path)

                with jobs_lock:
                    jobs[job_id]["message"] = (
                        f"Scene {index + 1}/{len(selected)} ডাউনলোড হয়েছে"
                    )

            except Exception as error:
                app.logger.warning(
                    "Scene download failed: %s",
                    str(error)
                )

        if not source_videos:
            raise RuntimeError("কোনো Scene ডাউনলোড করা যায়নি")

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
            jobs[job_id]["message"] = (
                f"{len(source_videos)}টি Scene দিয়ে ভিডিও তৈরি হচ্ছে"
            )

        output_file = create_video(
            topic,
            script,
            voice_file,
            source_videos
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
        cleanup = [voice_file] + source_videos

        for path in cleanup:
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
            "error": "Topic এবং Script দুটোই দিতে হবে"
        }), 400

    job_id = uuid.uuid4().hex

    with jobs_lock:
        jobs[job_id] = {
            "status": "queued",
            "message": "কাজ শুরু হচ্ছে",
            "video_url": None,
            "error": None
        }

    thread = threading.Thread(
        target=generate_video_job,
        args=(job_id, topic, script),
        daemon=True
    )
    thread.start()

    return jsonify({
        "success": True,
        "job_id": job_id,
        "message": "সার্ভারে অনুরোধ পাঠানো হয়েছে"
    }), 202


@app.get("/job/<job_id>")
def get_job(job_id):
    with jobs_lock:
        job = jobs.get(job_id)

        if not job:
            return jsonify({"error": "Job পাওয়া যায়নি"}), 404

        return jsonify(job)


@app.get("/video/<filename>")
def get_video(filename):
    path = os.path.join(UPLOAD_FOLDER, filename)

    if not os.path.isfile(path):
        return jsonify({"error": "ভিডিও ফাইল পাওয়া যায়নি"}), 404

    return send_file(
        path,
        mimetype="video/mp4",
        as_attachment=True,
        download_name=filename
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
