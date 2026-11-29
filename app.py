
import os
import uuid
import json
import shutil
import sqlite3
import threading
import traceback
import requests

from flask import Flask, request, jsonify, send_file
from voice_engine import create_voice
from video_engine import create_video, download_video
from research_engine import create_script


app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

DATABASE_PATH = os.environ.get(
    "DATABASE_PATH",
    os.path.join(UPLOAD_FOLDER, "jobs.sqlite3")
)

os.makedirs(os.path.dirname(os.path.abspath(DATABASE_PATH)), exist_ok=True)

PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "")
MAX_CLIP_SIZE = 20 * 1024 * 1024

ALLOWED_ORIGIN = "https://sargodev8119-hash.github.io"

db_lock = threading.RLock()


# =====================================
# DATABASE
# =====================================

def get_db():
    conn = sqlite3.connect(
        DATABASE_PATH,
        timeout=30
    )
    conn.row_factory = sqlite3.Row
    return conn


def init_database():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY,
                job_data TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()


def save_job(job_id, data):
    with db_lock:
        with get_db() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO jobs
                (job_id, job_data, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
            """, (
                job_id,
                json.dumps(data, ensure_ascii=False, default=str)
            ))
            conn.commit()


def get_saved_job(job_id):
    with get_db() as conn:
        row = conn.execute(
            "SELECT job_data FROM jobs WHERE job_id = ?",
            (job_id,)
        ).fetchone()

    if not row:
        return None

    return json.loads(row["job_data"])


def update_job(job_id, **values):
    with db_lock:
        job = get_saved_job(job_id)

        if job is None:
            app.logger.error("Job not found during update: %s", job_id)
            return

        job.update(values)
        save_job(job_id, job)


init_database()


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


# =====================================
# HOME AND HEALTH
# =====================================

@app.get("/")
def home():
    return jsonify({
        "app": "AutoTube AI",
        "version": "5.0",
        "status": "running",
        "database": "connected"
    })


@app.get("/health")
def health():
    try:
        with get_db() as conn:
            conn.execute("SELECT 1").fetchone()

        return jsonify({
            "success": True,
            "status": "Online",
            "version": "5.0",
            "database": "connected"
        })

    except Exception as error:
        app.logger.exception("Health check failed")
        return jsonify({
            "success": False,
            "error": str(error)
        }), 500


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
        return jsonify({
            "success": False,
            "error": "Topic দিন"
        }), 400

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

        if not os.path.isfile(filename):
            raise RuntimeError("Audio তৈরি হয়নি")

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

        # STEP 5: VIDEO MODE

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

        # STEP 6: RENDER

        update_job(
            job_id,
            message="ভিডিও Render হচ্ছে"
        )

        output_file = create_video(
            topic,
            script,
            voice_file,
            source_videos
        )

        if not output_file or not os.path.isfile(output_file):
            raise RuntimeError("ভিডিও ফাইল তৈরি হয়নি")

        # SAVE VIDEO INSIDE UPLOADS

        output_file = os.path.abspath(output_file)

        if os.path.dirname(output_file) != os.path.abspath(UPLOAD_FOLDER):
            extension = os.path.splitext(output_file)[1] or ".mp4"

            final_filename = uuid.uuid4().hex + extension
            final_path = os.path.join(
                UPLOAD_FOLDER,
                final_filename
            )

            shutil.copy2(output_file, final_path)
        else:
            final_path = output_file
            final_filename = os.path.basename(final_path)

        if not os.path.isfile(final_path):
            raise RuntimeError("Final Video সংরক্ষণ হয়নি")

        # STEP 7: COMPLETE

        update_job(
            job_id,
            status="completed",
            message="ভিডিও তৈরি সম্পন্ন হয়েছে!",
            video_url="/video/" + final_filename,
            download_url="/download/" + final_filename,
            video_mode=mode
        )

        app.logger.info(
            "[%s] Video completed: %s",
            job_id,
            final_filename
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
                        "Temporary cleanup failed: %s",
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

    job_data = {
        "success": True,
        "job_id": job_id,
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
        # SAVE BEFORE STARTING THREAD

        save_job(job_id, job_data)

        thread = threading.Thread(
            target=generate_video_job,
            args=(job_id, topic, script),
            daemon=True
        )

        thread.start()

        app.logger.info("Job created: %s", job_id)

        return jsonify({
            "success": True,
            "job_id": job_id,
            "status": "queued",
            "message": "ভিডিও তৈরির কাজ শুরু হয়েছে"
        }), 202

    except Exception as error:
        app.logger.exception("Job start failed")

        update_job(
            job_id,
            status="failed",
            message="Job শুরু করা যায়নি",
            error=str(error)
        )

        return jsonify({
            "success": False,
            "error": str(error)
        }), 500


# =====================================
# JOB STATUS
# =====================================

@app.route("/job/<job_id>", methods=["GET", "OPTIONS"])
def get_job_status(job_id):
    if request.method == "OPTIONS":
        return "", 204

    try:
        job = get_saved_job(job_id)

        if not job:
            return jsonify({
                "success": False,
                "error": "Job পাওয়া যায়নি",
                "job_id": job_id
            }), 404

        return jsonify(job), 200

    except Exception as error:
        app.logger.exception("Job status error")

        return jsonify({
            "success": False,
            "error": str(error)
        }), 500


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
