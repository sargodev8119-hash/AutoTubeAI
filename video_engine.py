
import os
import uuid
import subprocess
import textwrap
import requests

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

MAX_SIZE = 20 * 1024 * 1024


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


def get_duration(audio_file):
    result = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            audio_file
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30
    )

    duration = float(result.stdout.strip())

    return max(15, min(duration, 120))


def find_bengali_font():
    for root, dirs, files in os.walk("/usr/share/fonts"):
        for filename in files:
            lower = filename.lower()

            if (
                "bengali" in lower
                and lower.endswith((".ttf", ".otf"))
                and "bold" not in lower
            ):
                return os.path.join(root, filename)

    fallback = (
        "/usr/share/fonts/truetype/dejavu/"
        "DejaVuSans.ttf"
    )

    if os.path.isfile(fallback):
        return fallback

    raise RuntimeError("Font পাওয়া যায়নি")


def create_graphics_video(topic, script, voice_file):
    duration = get_duration(voice_file)

    output = os.path.join(
        UPLOAD_FOLDER,
        f"{uuid.uuid4().hex}.mp4"
    )

    topic_file = os.path.join(
        UPLOAD_FOLDER,
        f"{uuid.uuid4().hex}.txt"
    )

    summary_file = os.path.join(
        UPLOAD_FOLDER,
        f"{uuid.uuid4().hex}.txt"
    )

    font = find_bengali_font()

    # Topic ও Script-এর ছোট অংশ Graphics-এ দেখানো
    title = "\n".join(
        textwrap.wrap(topic, width=22)[:3]
    )

    summary = "\n".join(
        textwrap.wrap(
            script.replace("\n", " "),
            width=42
        )[:7]
    )

    with open(topic_file, "w", encoding="utf-8") as f:
        f.write(title)

    with open(summary_file, "w", encoding="utf-8") as f:
        f.write(summary)

    filters = (
        "[0:v]"
        "drawbox=x=0:y=0:w=iw:h=480:"
        "color=0x101827:t=fill,"
        "drawbox=x=0:y=0:w=iw:h=75:"
        "color=0x172b48:t=fill,"
        "drawtext=fontfile='" + font + "':"
        "text='AUTOTUBE AI DOCUMENTARY':"
        "fontcolor=0x60A5FA:fontsize=23:"
        "x=30:y=24,"
        "drawbox=x=45:y=110:w=764:h=190:"
        "color=0x1E293B@0.95:t=fill,"
        "drawbox=x=45:y=110:w=6:h=190:"
        "color=0x3985FF:t=fill,"
        "drawtext=fontfile='" + font + "':"
        "textfile='" + topic_file + "':"
        "fontcolor=white:fontsize=34:"
        "x=(w-text_w)/2:y=145:"
        "line_spacing=12,"
        "drawtext=fontfile='" + font + "':"
        "textfile='" + summary_file + "':"
        "fontcolor=white:fontsize=19:"
        "x=55:y=325:line_spacing=10,"
        "drawbox=x=45:y=420:w=764:h=5:"
        "color=white@0.25:t=fill,"
        "drawbox=x=45:y=420:"
        "w='max(1,764*t/" + str(duration) + ")':"
        "h=5:color=0x3985FF:t=fill,"
        "drawbox=x='mod(t*130,850)':"
        "y=390:w=55:h=5:"
        "color=0x60A5FA:t=fill,"
        "format=yuv420p"
        "[v]"
    )

    command = [
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i",
        f"color=c=0x101827:s=854x480:r=24:d={duration}",
        "-i", voice_file,
        "-filter_complex", filters,
        "-map", "[v]",
        "-map", "1:a:0",
        "-t", str(duration),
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
            raise RuntimeError("Graphics Video তৈরি হয়নি")

        return output

    finally:
        for path in [topic_file, summary_file]:
            if os.path.exists(path):
                os.remove(path)


def create_video(topic, script, voice_file, video_files=None):

    if not os.path.isfile(voice_file):
        raise FileNotFoundError("Voice file পাওয়া যায়নি")

    video_files = [
        path for path in (video_files or [])
        if path and os.path.isfile(path)
    ]

    # Pixabay Clip না থাকলে Graphics Fallback
    if not video_files:
        return create_graphics_video(
            topic,
            script,
            voice_file
        )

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
            "crop=854:480,fps=24,trim=duration=15,"
            "setpts=PTS-STARTPTS"
            f"[v{i}]"
        )

    concat_inputs = "".join(
        f"[v{i}]" for i in range(len(video_files))
    )

    filters.append(
        f"{concat_inputs}"
        f"concat=n={len(video_files)}:v=1:a=0[base]"
    )

    filters.append(
        "[base]"
        "drawbox=x=0:y=0:w=iw:h=75:"
        "color=black@0.45:t=fill,"
        "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:"
        "text='MODERN DOCUMENTARY':"
        "fontcolor=white:fontsize=26:x=35:y=23"
        "[finalvideo]"
    )

    command += [
        "-filter_complex", ";".join(filters),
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
