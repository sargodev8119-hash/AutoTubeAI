
import os
import uuid
import requests
import subprocess

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

MAX_SIZE = 20 * 1024 * 1024  # 20 MB


def download_video(url):
    filename = os.path.join(
        UPLOAD_FOLDER,
        f"{uuid.uuid4().hex}.mp4"
    )

    total = 0

    try:
        with requests.get(
            url,
            stream=True,
            timeout=(20, 90)
        ) as response:

            response.raise_for_status()

            content_length = response.headers.get("content-length")

            if content_length and int(content_length) > MAX_SIZE:
                raise ValueError("ভিডিও ২০ MB-এর বেশি")

            with open(filename, "wb") as file:
                for chunk in response.iter_content(128 * 1024):
                    if not chunk:
                        continue

                    total += len(chunk)

                    if total > MAX_SIZE:
                        raise ValueError("ভিডিও ২০ MB-এর বেশি")

                    file.write(chunk)

        if total == 0:
            raise ValueError("ভিডিও ফাইল খালি")

        return filename

    except Exception:
        if os.path.exists(filename):
            os.remove(filename)
        raise


def create_video(topic, script, voice_file, video_files):
    if not os.path.isfile(voice_file):
        raise FileNotFoundError("Voice file পাওয়া যায়নি")

    if not video_files:
        raise ValueError("ভিডিও ক্লিপ পাওয়া যায়নি")

    output = os.path.join(
        UPLOAD_FOLDER,
        f"{uuid.uuid4().hex}.mp4"
    )

    command = [
        "ffmpeg",
        "-y",
        "-stream_loop", "-1",
        "-i", video_files[0],
        "-i", voice_file,
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-vf",
        "scale=854:480:force_original_aspect_ratio=decrease,"
        "pad=854:480:(ow-iw)/2:(oh-ih)/2",
        "-r", "24",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "30",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "96k",
        "-af", "apad",
        "-t", "60",
        "-movflags", "+faststart",
        output
    ]

    try:
        subprocess.run(
            command,
            check=True,
            timeout=300,
            capture_output=True,
            text=True
        )

        if not os.path.isfile(output):
            raise RuntimeError("ভিডিও তৈরি হয়নি")

        return output

    except Exception:
        if os.path.exists(output):
            os.remove(output)
        raise
