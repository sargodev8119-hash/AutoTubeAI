
import os
import requests
import subprocess
import uuid

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def create_video(topic, script, voice_file, video_files):
    """
    Documentary video composer.
    Combines downloaded scenes, narration and subtitles.
    """

    if not video_files:
        raise ValueError("কোনো ভিডিও ক্লিপ পাওয়া যায়নি")

    if not os.path.exists(voice_file):
        raise FileNotFoundError("Voice file পাওয়া যায়নি")

    output = os.path.join(
        UPLOAD_FOLDER,
        f"{uuid.uuid4().hex}.mp4"
    )

    # প্রথম সংস্করণে একটি ক্লিপ ও Voice ব্যবহার
    command = [
        "ffmpeg",
        "-y",
        "-stream_loop", "-1",
        "-i", video_files[0],
        "-i", voice_file,
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,"
               "pad=1280:720:(ow-iw)/2:(oh-ih)/2",
        "-c:a", "aac",
        "-b:a", "128k",
        "-t", "60",
        "-shortest",
        "-pix_fmt", "yuv420p",
        output
    ]

    subprocess.run(command, check=True)

    return output
  
