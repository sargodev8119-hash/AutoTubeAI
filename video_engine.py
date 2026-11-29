
import os
import uuid
import requests
import subprocess

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def download_video(url):
    filename = os.path.join(
        UPLOAD_FOLDER,
        f"{uuid.uuid4().hex}.mp4"
    )

    response = requests.get(
        url,
        stream=True,
        timeout=60
    )
    response.raise_for_status()

    total = 0
    max_size = 50 * 1024 * 1024

    with open(filename, "wb") as file:
        for chunk in response.iter_content(1024 * 256):
            if not chunk:
                continue

            total += len(chunk)

            if total > max_size:
                file.close()
                os.remove(filename)
                raise ValueError("ভিডিও ফাইল অনেক বড়")

            file.write(chunk)

    return filename


def create_video(topic, script, voice_file, video_files):
    if not os.path.exists(voice_file):
        raise FileNotFoundError("Voice file পাওয়া যায়নি")

    if not video_files:
        raise ValueError("কোনো ভিডিও ক্লিপ পাওয়া যায়নি")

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
        "scale=1280:720:force_original_aspect_ratio=decrease,"
        "pad=1280:720:(ow-iw)/2:(oh-ih)/2",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-af", "apad",
        "-t", "60",
        "-movflags", "+faststart",
        output
    ]

    subprocess.run(
        command,
        check=True,
        timeout=300
    )

    return output
    
