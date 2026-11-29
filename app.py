
import os
import uuid
import threading
import traceback
import requests

from flask import Flask, request, jsonify, send_file
from voice_engine import create_voice
from video_engine import create_video, download_video
from research_engine import create_script


app = Flask(__name__)

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "")
MAX_CLIP_SIZE = 20 * 1024 * 1024

ALLOWED_ORIGIN = "https://sargodev8119-hash.github.io"

jobs = {}
jobs_lock = threading.Lock()


# =====================================
# CORS
# =====================================

@app.after_request
def add_cors_headers(response):
    origin = request.headers.get("Origin")

    if origin == ALLOWED_ORIGIN:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Methods"] = (
            "GET, POST, OPTIONS"
        )
        response.headers["Access-Control-Allow-Headers"] = (
            "Content-Type"
        )
        response.headers["Access-Control-Max-Age"] = "86400"
        response.headers["Vary"] = "Origin"

    response.headers["Cache-Control"] = "no-store"

    return response


def update_job(job_id, **values):
    with jobs_lock:
        if job_id in jobs:
            jobs[job_id].update(values)


# =====================================
# HOME AND HEALTH
# =====================================

@app.get("/")
def home():
    return jsonify({
        "app": "AutoTube AI",
        "version": "4.0",
        "status": "running"
    })


@app.get("/health")
def health():
    return jsonify({
        "success": True,
        "status": "Online",
        "version": "4.0"
    })


# =====================================
# PIXABAY
# =====================================

def search_pixabay(topic):
    if not PIXABAY_API_KEY:
        app.logger.warning("Pixabay API key missing")
        return []

    try:
        response = requests.get(
            "https://pixabay.com/api/videos/",
            params={
                "key": PIXABAY_API_KEY,
                "q": topic,
                "per_page": 12,
                "safesearch": "true"
            },
            timeout=25
        )

        if response.status_code == 429:
            app.logger.warning("Pixabay rate limit")
            return []

        response.raise_for_status()

        videos = []

        for item in response.json().get("hits", []):
            variants = item.get("videos", {})

            for quality in ("tiny", "small", "medium"):
                candidate = variants.get(quality)

                if not candidate:
                    continue

                url = candidate.get("url")
                size = candidate.get("size")

                if not url:
                    continue

                if size and size > MAX_CLIP_SIZE:
                    continue

                videos.append({
                    "url": url,
                    "size": size
                })

                break

        return videos

    except Exception:
        app.logger.exception("Pixabay search failed")
        return []


@app.post("/search-videos")
def search_videos():
    data = request.get_json(silent=True) or {}
    topic = (data.get("topic") or "").strip()

    if not topic:
        return jsonify({"error": "Topic দিন"}), 400

    videos = search_pixabay(topic)

    return jsonify({
        "success": True,
        "videos": videos,
        "count": len(videos),
        "graphics_fallback": len(videos) == 0
    })


# =====================================
# VOICE TEST
# =====================================

@app.post("/test-voice")
def test_voice():
    data = request.get_json(silent=True) or {}
    script = (data.get("script") or "").strip()

    if not script:
        return jsonify({"error": "Script দিন"}), 400

    filename = os.path.join(
        UPLOAD_FOLDER,
        uuid.uuid4().hex + ".mp3"
    )

    try:
        create_voice(
            script,
            filename,
            voice="bn-BD-PradeepNeural"
        )

        return jsonify({
            "success": True,
            "audio_url": "/audio/" + os.path.basename(filename)
        })

    except Exception as error:
        app.logger.exception("Voice generation failed")

        return jsonify({
            "success": False,
            "error": str(error)
        }), 500


@app.get("/audio/<filename>")
def get_audio(filename):
    filename = os.path.basename(filename)
    path = os.path.join(UPLOAD_FOLDER, filename)

    if not os.path.isfile(path):
        return jsonify({"error": "Audio পাওয়া যায়নি"}), 404

    return send_file(path, mimetype="audio/mpeg")


# =====================================
# VIDEO GENERATION WORKER
# =====================================

def generate_video_job(job_id, topic, supplied_script):
    voice_file = None
    source_videos = []

    try:
        app.logger.info("[%s] Job started", job_id)

        update_job(
            job_id,
            status="processing",
            message="বাংলা Script তৈরি হচ্ছে"
        )

        # STEP 1: SCRIPT

        if supplied_script:
            script = supplied_script
            sources = []

        else:
            app.logger.info("[%s] Research started", job_id)

            result = create_script(topic)

            if not isinstance(result, dict):
                raise RuntimeError(
                    "Research Engine সঠিক ফলাফল দেয়নি"
                )

            if not result.get("success"):
                raise RuntimeError(
                    result.get("message", "Script তৈরি হয়নি")
                )

            script = (result.get("script") or "").strip()
            sources = result.get("sources", [])

        if not script:
            raise RuntimeError("Script খালি")

        update_job(
            job_id,
            script=script,
            sources=sources,
            message="বাংলা Script তৈরি হয়েছে"
        )

        # STEP 2: VOICE

        app.logger.info("[%s] Voice generation started", job_id)

        update_job(
            job_id,
            message="বাংলা Voice তৈরি হচ্ছে"
        )

        voice_file = os.path.join(
            UPLOAD_FOLDER,
            uuid.uuid4().hex + ".mp3"
        )

        create_voice(
            script,
            voice_file,
            voice="bn-BD-PradeepNeural"
        )

        if not os.path.isfile(voice_file):
            raise RuntimeError("Voice ফাইল তৈরি হয়নি")

        # STEP 3: PIXABAY

        update_job(
            job_id,
            message="ভিডিও Scene খোঁজা হচ্ছে"
        )

        videos = search_pixabay(topic)

        # STEP 4: DOWNLOAD

        for index, video in enumerate(videos[:3]):
            try:
                update_job(
                    job_id,
                    message=f"Scene {index + 1} ডাউনলোড হচ্ছে"
                )

                path = download_video(video["url"])

                if path and os.path.isfile(path):
                    source_videos.append(path)

            except Exception:
                app.logger.exception(
                    "[%s] Scene download failed",
                    job_id
                )

        # STEP 5: GRAPHICS OR VIDEO CLIPS

        if not source_videos:
            mode = "graphics"
            message = "Graphics দিয়ে ভিডিও তৈরি হচ্ছে"
        else:
            mode = "clips"
            message = "ভিডিও Clip দিয়ে তৈরি হচ্ছে"

        update_job(
            job_id,
            message=message,
            video_mode=mode
        )

        # STEP 6: VIDEO

        app.logger.info("[%s] Video rendering started", job_id)

        output_file = create_video(
            topic,
            script,
            voice_file,
            source_videos
        )

        if not output_file or not os.path.isfile(output_file):
            raise RuntimeError("ভিডিও ফাইল তৈরি হয়নি")

        output_file = os.path.abspath(output_file)

        filename = os.path.basename(output_file)

        update_job(
            job_id,
            status="completed",
            message="ভিডিও তৈরি সম্পন্ন হয়েছে!",
            video_url="/video/" + filename,
            download_url="/download/" + filename,
            video_mode=mode
        )

        app.logger.info(
            "[%s] Video completed: %s",
            job_id,
            filename
        )

    except Exception as error:
        app.logger.error(
            "[%s] VIDEO GENERATION FAILED:\n%s",
            job_id,
            traceback.format_exc()
        )

        update_job(
            job_id,
            status="failed",
            message="ভিডিও তৈরি করা যায়নি",
            error=str(error)
        )

    finally:
        for path in [voice_file] + source_videos:
            if path and os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    app.logger.warning(
                        "Temporary file cleanup failed: %s",
                        path
                    )


# =====================================
# GENERATE API
# =====================================

@app.route("/generate", methods=["POST", "OPTIONS"])
def generate():
    if request.method == "OPTIONS":
        return "", 204

    data = request.get_json(silent=True) or {}

    topic = (data.get("topic") or "").strip()
    script = (data.get("script") or "").strip()

    if not topic:
        return jsonify({
            "success": False,
            "error": "ভিডিওর Topic লিখুন"
        }), 400

    if len(topic) > 200:
        return jsonify({
            "success": False,
            "error": "Topic অনেক বড়"
        }), 400

    job_id = uuid.uuid4().hex

    with jobs_lock:
        jobs[job_id] = {
            "status": "queued",
            "message": "কাজ শুরু হচ্ছে",
            "topic": topic,
            "script": None,
            "sources": [],
            "video_url": None,
            "download_url": None,
            "video_mode": None,
            "error": None
        }

    try:
        thread = threading.Thread(
            target=generate_video_job,
            args=(job_id, topic, script),
            daemon=True
        )

        thread.start()

    except Exception as error:
        app.logger.exception("Thread start failed")

        update_job(
            job_id,
            status="failed",
            error=str(error),
            message="Job শুরু করা যায়নি"
        )

        return jsonify({
            "success": False,
            "error": str(error)
        }), 500

    app.logger.info("POST /generate job=%s", job_id)

    return jsonify({
        "success": True,
        "job_id": job_id,
        "message": "ভিডিও তৈরির কাজ শুরু হয়েছে"
    }), 202


# =====================================
# JOB STATUS
# =====================================

@app.get("/job/<job_id>")
def get_job(job_id):
    with jobs_lock:
        job = jobs.get(job_id)

        if not job:
            return jsonify({
                "success": False,
                "error": "Job পাওয়া যায়নি। সার্ভার Restart হয়ে থাকতে পারে।"
            }), 404

        result = dict(job)

    return jsonify(result)


# =====================================
# VIDEO PLAY
# =====================================

@app.get("/video/<filename>")
def get_video(filename):
    filename = os.path.basename(filename)
    path = os.path.join(UPLOAD_FOLDER, filename)

    if not os.path.isfile(path):
        return jsonify({
            "error": "ভিডিও ফাইল পাওয়া যায়নি"
        }), 404

    return send_file(
        path,
        mimetype="video/mp4",
        as_attachment=False,
        conditional=True
    )


# =====================================
# VIDEO DOWNLOAD
# =====================================

@app.get("/download/<filename>")
def download_file(filename):
    filename = os.path.basename(filename)
    path = os.path.join(UPLOAD_FOLDER, filename)

    if not os.path.isfile(path):
        return jsonify({
            "error": "ডাউনলোড ফাইল পাওয়া যায়নি"
        }), 404

    return send_file(
        path,
        mimetype="video/mp4",
        as_attachment=True,
        download_name=filename
    )


# =====================================
# SERVER
# =====================================

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False,
        threaded=True
    )
