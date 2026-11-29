
import os
import uuid
import threading
import traceback
import requests

from flask import Flask, request, jsonify, send_file
from flask_cors import CORS

from voice_engine import create_voice
from video_engine import create_video, download_video
from research_engine import create_script


app = Flask(__name__)
CORS(app)

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "")
MAX_CLIP_SIZE = 20 * 1024 * 1024

jobs = {}
jobs_lock = threading.Lock()


def update_job(job_id, **values):
    with jobs_lock:
        if job_id in jobs:
            jobs[job_id].update(values)


@app.get("/")
def home():
    return jsonify({
        "app": "AutoTube AI",
        "version": "3.1",
        "status": "running",
        "features": [
            "Automatic Bengali Script",
            "Bengali AI Voice",
            "Pixabay Video Scenes",
            "Graphics Fallback",
            "Automatic Video Generation",
            "Video Download"
        ]
    })


@app.get("/health")
def health():
    return jsonify({"status": "Online"})


def search_pixabay(topic):
    if not PIXABAY_API_KEY:
        app.logger.warning("Pixabay API key is missing")
        return []

    try:
        response = requests.get(
            "https://pixabay.com/api/videos/",
            params={
                "key": PIXABAY_API_KEY,
                "q": topic,
                "per_page": 20,
                "safesearch": "true"
            },
            timeout=25
        )

        if response.status_code == 429:
            app.logger.warning("Pixabay rate limit reached")
            return []

        response.raise_for_status()
        data = response.json()

        videos = []

        for item in data.get("hits", []):
            variants = item.get("videos", {})

            for quality in ["tiny", "small", "medium"]:
                candidate = variants.get(quality)

                if not candidate:
                    continue

                url = candidate.get("url")

                if not url:
                    continue

                size = candidate.get("size")

                if size and size > MAX_CLIP_SIZE:
                    continue

                videos.append({
                    "url": url,
                    "size": size,
                    "quality": quality
                })

                break

        return videos

    except Exception:
        app.logger.warning(
            "Pixabay search failed:\n%s",
            traceback.format_exc()
        )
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
        create_voice(
            script,
            filename,
            voice="bn-BD-PradeepNeural"
        )

        return jsonify({
            "success": True,
            "audio_url": f"/audio/{os.path.basename(filename)}"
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


def generate_video_job(job_id, topic, supplied_script):
    voice_file = None
    source_videos = []
    output_file = None

    try:
        # STEP 1: Script তৈরি
        update_job(
            job_id,
            status="processing",
            message="বাংলা Script তৈরি হচ্ছে"
        )

        if supplied_script:
            script = supplied_script
            sources = []
        else:
            result = create_script(topic)

            if not isinstance(result, dict):
                raise RuntimeError(
                    "Research Engine থেকে সঠিক ফলাফল পাওয়া যায়নি"
                )

            if not result.get("success"):
                raise RuntimeError(
                    result.get(
                        "message",
                        "নির্ভরযোগ্য তথ্য পাওয়া যায়নি"
                    )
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

        # STEP 2: Voice তৈরি
        update_job(
            job_id,
            message="বাংলা Voice তৈরি হচ্ছে"
        )

        voice_file = os.path.join(
            UPLOAD_FOLDER,
            f"{uuid.uuid4().hex}.mp3"
        )

        create_voice(
            script,
            voice_file,
            voice="bn-BD-PradeepNeural"
        )

        if not os.path.isfile(voice_file):
            raise RuntimeError("Voice ফাইল তৈরি হয়নি")

        # STEP 3: Pixabay থেকে Scene খোঁজা
        update_job(
            job_id,
            message="ভিডিও Scene খোঁজা হচ্ছে"
        )

        videos = search_pixabay(topic)
        selected = videos[:4]

        # STEP 4: Scene ডাউনলোড
        for index, video in enumerate(selected):
            try:
                update_job(
                    job_id,
                    message=(
                        f"Scene {index + 1}/"
                        f"{len(selected)} ডাউনলোড হচ্ছে"
                    )
                )

                path = download_video(video["url"])
                source_videos.append(path)

            except Exception:
                app.logger.warning(
                    "Scene download failed:\n%s",
                    traceback.format_exc()
                )

        # STEP 5: Graphics fallback
        if not source_videos:
            update_job(
                job_id,
                message=(
                    "ভিডিও ক্লিপ পাওয়া যায়নি। "
                    "Graphics দিয়ে ভিডিও তৈরি হচ্ছে"
                ),
                video_mode="graphics"
            )
        else:
            update_job(
                job_id,
                message=(
                    f"{len(source_videos)}টি Scene দিয়ে "
                    "ভিডিও তৈরি হচ্ছে"
                ),
                video_mode="clips"
            )

        # STEP 6: ভিডিও তৈরি
        output_file = create_video(
            topic,
            script,
            voice_file,
            source_videos
        )

        if not output_file or not os.path.isfile(output_file):
            raise RuntimeError("ভিডিও ফাইল তৈরি হয়নি")

        filename = os.path.basename(output_file)

        update_job(
            job_id,
            status="completed",
            message="ভিডিও তৈরি সম্পন্ন হয়েছে!",
            video_url=f"/video/{filename}",
            video_mode=(
                "clips" if source_videos else "graphics"
            )
        )

    except Exception as error:
        app.logger.error(
            "Video generation failed:\n%s",
            traceback.format_exc()
        )

        update_job(
            job_id,
            status="failed",
            message="ভিডিও তৈরি করা যায়নি",
            error=str(error)
        )

    finally:
        cleanup = [voice_file] + source_videos

        for path in cleanup:
            if path and os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    app.logger.warning(
                        "Temporary file cleanup failed: %s",
                        path
                    )


@app.post("/generate")
def generate():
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
            "video_mode": None,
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
        "message": "ভিডিও তৈরির কাজ শুরু হয়েছে"
    }), 202


@app.get("/job/<job_id>")
def get_job(job_id):
    with jobs_lock:
        job = jobs.get(job_id)

        if not job:
            return jsonify({
                "error": "Job পাওয়া যায়নি"
            }), 404

        return jsonify(job)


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
        as_attachment=True,
        download_name=filename
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port
    )
