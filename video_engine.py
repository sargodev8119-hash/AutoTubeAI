
import os
import uuid
import subprocess

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

MAX_SIZE = 20 * 1024 * 1024


def download_video(url):
    import requests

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

            length = response.headers.get("content-length")

            if length and int(length) > MAX_SIZE:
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

    video_files = [
        path for path in video_files
        if path and os.path.isfile(path)
    ]

    if not video_files:
        raise ValueError("কোনো ভিডিও ক্লিপ পাওয়া যায়নি")

    # সর্বোচ্চ ৪টি আলাদা Scene
    video_files = video_files[:4]

    output = os.path.join(
        UPLOAD_FOLDER,
        f"{uuid.uuid4().hex}.mp4"
    )

    command = ["ffmpeg", "-y"]

    for path in video_files:
        command += [
            "-stream_loop", "-1",
            "-i", path
        ]

    audio_index = len(video_files)

    command += ["-i", voice_file]

    filters = []

    for i in range(len(video_files)):
        filters.append(
            f"[{i}:v]"
            "scale=854:480:force_original_aspect_ratio=increase,"
            "crop=854:480,"
            "fps=24,"
            "trim=duration=15,"
            "setpts=PTS-STARTPTS"
            f"[v{i}]"
        )

    concat_inputs = "".join(
        f"[v{i}]" for i in range(len(video_files))
    )

    filters.append(
        f"{concat_inputs}"
        f"concat=n={len(video_files)}:v=1:a=0"
        "[base]"
    )

    filters.append(
        "[base]"
        "drawbox=x=0:y=0:w=iw:h=75:"
        "color=black@0.45:t=fill,"
        "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:"
        "text='MODERN DOCUMENTARY':"
        "fontcolor=white:fontsize=26:x=35:y=23,"
        "drawbox=x=35:y=390:w=400:h=5:"
        "color=white@0.25:t=fill,"
        "drawbox=x=35:y=390:w='min(400\\,t*7)':h=5:"
        "color=0x36A2FF:t=fill,"
        "drawbox=x=35:y=410:w=10:h=10:"
        "color=0x36A2FF:t=fill"
        "[finalvideo]"
    )

    filter_complex = ";".join(filters)

    command += [
        "-filter_complex", filter_complex,
        "-map", "[finalvideo]",
        "-map", f"{audio_index}:a:0",
        "-af", "apad",
        "-t", "60",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "29",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "96k",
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
