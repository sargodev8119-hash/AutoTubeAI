
import os
import re
import glob
import math
import uuid
import shutil
import subprocess
import requests

from PIL import Image, ImageDraw, ImageFont, ImageFilter


# ==========================================
# AUTOTUBE AI - GRAPHICS VIDEO ENGINE
# ==========================================

WIDTH = 1280
HEIGHT = 720
FPS = 24

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

MAX_DOWNLOAD_SIZE = 20 * 1024 * 1024


# ==========================================
# FONT
# ==========================================

def find_font():
    paths = [
        "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansBengali[wght].ttf",
        "/usr/share/fonts/truetype/noto/NotoSansBengaliUI-Regular.ttf",
    ]

    for path in paths:
        if os.path.isfile(path):
            return path

    found = glob.glob(
        "/usr/share/fonts/**/*Bengali*.ttf",
        recursive=True
    )

    if found:
        return found[0]

    return None


FONT_PATH = find_font()


def get_font(size):
    if not FONT_PATH:
        raise RuntimeError(
            "বাংলা ফন্ট পাওয়া যায়নি। Dockerfile-এ fonts-noto-core ইনস্টল করুন।"
        )

    try:
        return ImageFont.truetype(
            FONT_PATH,
            size,
            layout_engine=ImageFont.Layout.RAQM
        )
    except Exception:
        return ImageFont.truetype(FONT_PATH, size)


# ==========================================
# DOWNLOAD VIDEO
# ==========================================

def download_video(url):
    if not url or not url.startswith(("http://", "https://")):
        raise ValueError("সঠিক ভিডিও URL দেওয়া হয়নি")

    filename = "source_" + uuid.uuid4().hex + ".mp4"
    output = os.path.join(UPLOAD_DIR, filename)

    total = 0

    try:
        response = requests.get(
            url,
            stream=True,
            timeout=(15, 60),
            headers={"User-Agent": "Mozilla/5.0"}
        )

        response.raise_for_status()

        with open(output, "wb") as file:
            for chunk in response.iter_content(8192):
                if not chunk:
                    continue

                total += len(chunk)

                if total > MAX_DOWNLOAD_SIZE:
                    raise ValueError(
                        "ডাউনলোড ভিডিও 20 MB সীমা অতিক্রম করেছে"
                    )

                file.write(chunk)

        if total == 0:
            raise RuntimeError("ডাউনলোড করা ভিডিও খালি")

        return output

    except Exception:
        if os.path.exists(output):
            os.remove(output)
        raise

    finally:
        if "response" in locals():
            response.close()


# ==========================================
# TEXT PROCESSING
# ==========================================

def clean_text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def split_script(script):
    script = clean_text(script)

    if not script:
        raise ValueError("স্ক্রিপ্ট খালি")

    sentences = re.split(
        r"(?<=[।!?])\s*",
        script
    )

    sentences = [
        x.strip()
        for x in sentences
        if x.strip()
    ]

    scenes = []
    current = ""

    for sentence in sentences:
        if len(current) + len(sentence) < 125:
            current = (current + " " + sentence).strip()
        else:
            if current:
                scenes.append(current)
            current = sentence

    if current:
        scenes.append(current)

    # 12টির বেশি দৃশ্য হলে একত্র করা
    while len(scenes) > 12:
        new_scenes = []

        for i in range(0, len(scenes), 2):
            group = scenes[i:i + 2]
            new_scenes.append(" ".join(group))

        scenes = new_scenes

    return scenes


def wrap_text(draw, text, font, max_width):
    words = text.split()
    lines = []
    current = ""

    for word in words:
        test = (current + " " + word).strip()

        box = draw.textbbox((0, 0), test, font=font)

        if box[2] - box[0] <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    return lines


def draw_text_block(
    draw,
    text,
    font,
    y,
    fill,
    max_width=1050,
    spacing=20
):
    lines = wrap_text(
        draw,
        text,
        font,
        max_width
    )

    for line in lines:
        box = draw.textbbox((0, 0), line, font=font)
        text_width = box[2] - box[0]

        x = (WIDTH - text_width) // 2

        draw.text(
            (x, y),
            line,
            font=font,
            fill=fill,
            stroke_width=1,
            stroke_fill=(5, 10, 25)
        )

        y += box[3] - box[1] + spacing

    return y


# ==========================================
# BACKGROUND
# ==========================================

PALETTES = [
    ((5, 12, 35), (20, 55, 100), (40, 190, 255)),
    ((18, 8, 42), (65, 25, 100), (190, 90, 255)),
    ((5, 30, 35), (15, 85, 80), (40, 230, 180)),
    ((35, 10, 25), (100, 30, 55), (255, 125, 95)),
    ((8, 18, 45), (30, 45, 110), (110, 170, 255)),
    ((35, 22, 5), (100, 65, 20), (255, 190, 70)),
]


def make_background(index):
    top, bottom, accent = PALETTES[
        index % len(PALETTES)
    ]

    image = Image.new("RGB", (WIDTH, HEIGHT))
    draw = ImageDraw.Draw(image)

    # Smooth vertical gradient
    for y in range(HEIGHT):
        t = y / HEIGHT

        color = tuple(
            int(top[i] * (1 - t) + bottom[i] * t)
            for i in range(3)
        )

        draw.line(
            (0, y, WIDTH, y),
            fill=color
        )

    # Soft glow
    glow = Image.new(
        "RGBA",
        (WIDTH, HEIGHT),
        (0, 0, 0, 0)
    )

    gd = ImageDraw.Draw(glow)

    gd.ellipse(
        (790, 100, 1320, 620),
        fill=(*accent, 65)
    )

    glow = glow.filter(
        ImageFilter.GaussianBlur(100)
    )

    image = Image.alpha_composite(
        image.convert("RGBA"),
        glow
    ).convert("RGB")

    return image, accent


# ==========================================
# GRAPHIC ELEMENTS
# ==========================================

def draw_globe(draw, accent):
    cx, cy, radius = 1010, 390, 165

    draw.ellipse(
        (
            cx - radius,
            cy - radius,
            cx + radius,
            cy + radius
        ),
        outline=accent,
        width=5
    )

    draw.ellipse(
        (
            cx - 80,
            cy - radius,
            cx + 80,
            cy + radius
        ),
        outline=accent,
        width=3
    )

    draw.ellipse(
        (
            cx - radius,
            cy - 65,
            cx + radius,
            cy + 65
        ),
        outline=accent,
        width=3
    )

    draw.arc(
        (
            cx - radius,
            cy - radius,
            cx + radius,
            cy + radius
        ),
        30,
        150,
        fill=(255, 255, 255),
        width=3
    )


def draw_radar(draw, accent):
    cx, cy = 1010, 385

    for radius in [55, 105, 155]:
        draw.ellipse(
            (
                cx - radius,
                cy - radius,
                cx + radius,
                cy + radius
            ),
            outline=accent,
            width=3
        )

    draw.line(
        (cx - 180, cy, cx + 180, cy),
        fill=accent,
        width=2
    )

    draw.line(
        (cx, cy - 180, cx, cy + 180),
        fill=accent,
        width=2
    )

    draw.line(
        (cx, cy, cx + 120, cy - 110),
        fill=(255, 255, 255),
        width=5
    )

    for x, y in [
        (950, 300),
        (1100, 420),
        (1010, 480)
    ]:
        draw.ellipse(
            (x - 7, y - 7, x + 7, y + 7),
            fill=(255, 255, 255)
        )


def draw_bars(draw, accent):
    heights = [110, 180, 145, 250, 205, 315]

    for i, height in enumerate(heights):
        x = 800 + i * 60

        draw.rounded_rectangle(
            (
                x,
                575 - height,
                x + 32,
                575
            ),
            radius=10,
            fill=accent
        )

    draw.line(
        (775, 575, 1190, 575),
        fill=(255, 255, 255),
        width=3
    )


def draw_timeline(draw, accent):
    y = 390

    draw.line(
        (770, y, 1190, y),
        fill=accent,
        width=6
    )

    for i in range(5):
        x = 780 + i * 100

        draw.ellipse(
            (
                x - 14,
                y - 14,
                x + 14,
                y + 14
            ),
            fill=(255, 255, 255),
            outline=accent,
            width=4
        )

        draw.line(
            (x, y + 20, x, y + 85),
            fill=accent,
            width=3
        )


def draw_panels(draw, accent):
    boxes = [
        (790, 230, 960, 350),
        (990, 230, 1170, 350),
        (790, 390, 960, 510),
        (990, 390, 1170, 510)
    ]

    for box in boxes:
        draw.rounded_rectangle(
            box,
            radius=20,
            fill=(15, 25, 60),
            outline=accent,
            width=4
        )

        x1, y1, x2, y2 = box
        cx = (x1 + x2) // 2
        cy = (y1 + y2) // 2

        draw.ellipse(
            (cx - 20, cy - 20, cx + 20, cy + 20),
            fill=accent
        )


# ==========================================
# SCENE CREATION
# ==========================================

def create_scene(
    topic,
    text,
    index,
    total,
    output_path
):
    image, accent = make_background(index)
    draw = ImageDraw.Draw(image)

    # Background grid
    for x in range(0, WIDTH, 70):
        draw.line(
            (x, 0, x, HEIGHT),
            fill=(25, 35, 65),
            width=1
        )

    for y in range(0, HEIGHT, 70):
        draw.line(
            (0, y, WIDTH, y),
            fill=(25, 35, 65),
            width=1
        )

    # Different graphic designs
    style = index % 5

    if style == 0:
        draw_globe(draw, accent)
    elif style == 1:
        draw_radar(draw, accent)
    elif style == 2:
        draw_bars(draw, accent)
    elif style == 3:
        draw_timeline(draw, accent)
    else:
        draw_panels(draw, accent)

    # Branding
    draw.rounded_rectangle(
        (50, 40, 325, 90),
        radius=18,
        fill=(10, 20, 45),
        outline=accent,
        width=2
    )

    draw.text(
        (70, 49),
        "AUTOTUBE AI",
        font=get_font(23),
        fill=(255, 255, 255)
    )

    # Scene counter
    draw.text(
        (1100, 55),
        f"{index + 1:02d}/{total:02d}",
        font=get_font(28),
        fill=accent
    )

    # Topic
    draw_text_block(
        draw,
        topic[:80],
        get_font(42),
        140,
        (255, 255, 255),
        1100,
        12
    )

    # Divider
    draw.rounded_rectangle(
        (110, 260, 1170, 267),
        radius=4,
        fill=accent
    )

    # Main text
    draw_text_block(
        draw,
        text,
        get_font(38),
        320,
        (250, 250, 255),
        1050,
        24
    )

    # Bottom progress
    draw.rounded_rectangle(
        (55, 660, 1225, 670),
        radius=5,
        fill=(50, 60, 85)
    )

    progress = int(
        1170 * (index + 1) / total
    )

    draw.rounded_rectangle(
        (55, 660, 55 + progress, 670),
        radius=5,
        fill=accent
    )

    draw.text(
        (55, 680),
        "BANGLA DOCUMENTARY",
        font=get_font(17),
        fill=(200, 210, 230)
    )

    image.save(
        output_path,
        "PNG",
        optimize=True
    )

    return output_path


# ==========================================
# AUDIO DURATION
# ==========================================

def get_audio_duration(audio_file):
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

    return float(result.stdout.strip())


# ==========================================
# MAIN VIDEO ENGINE
# ==========================================

def create_video(
    topic,
    script,
    voice_file,
    video_files=None
):
    topic = clean_text(topic)

    if isinstance(script, dict):
        script = script.get("script", "")

    script = clean_text(script)

    if not topic:
        raise ValueError("ভিডিওর বিষয় দেওয়া হয়নি")

    if not script:
        raise ValueError("ভিডিওর স্ক্রিপ্ট পাওয়া যায়নি")

    if not voice_file or not os.path.isfile(voice_file):
        raise FileNotFoundError("বাংলা ভয়েস ফাইল পাওয়া যায়নি")

    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg পাওয়া যায়নি")

    if not shutil.which("ffprobe"):
        raise RuntimeError("FFprobe পাওয়া যায়নি")

    duration = get_audio_duration(voice_file)

    if duration <= 0:
        raise ValueError("ভয়েসের দৈর্ঘ্য সঠিক নয়")

    scenes = split_script(script)

    total = len(scenes)

    # Scene duration based on word count
    weights = [
        max(1, len(scene.split()))
        for scene in scenes
    ]

    weight_total = sum(weights)

    durations = [
        duration * weight / weight_total
        for weight in weights
    ]

    job_id = uuid.uuid4().hex

    work_dir = os.path.join(
        UPLOAD_DIR,
        "work_" + job_id
    )

    os.makedirs(work_dir, exist_ok=True)

    output_file = os.path.join(
        UPLOAD_DIR,
        "autotube_" + job_id + ".mp4"
    )

    try:
        # Generate all graphics
        images = []

        for i, scene in enumerate(scenes):
            image_path = os.path.join(
                work_dir,
                f"scene_{i:02d}.png"
            )

            create_scene(
                topic,
                scene,
                i,
                total,
                image_path
            )

            images.append(image_path)

        # FFmpeg inputs
        command = ["ffmpeg", "-y"]

        for image_path, scene_duration in zip(
            images,
            durations
        ):
            command.extend([
                "-loop", "1",
                "-framerate", str(FPS),
                "-t", f"{scene_duration:.3f}",
                "-i", image_path
            ])

        audio_index = len(images)

        command.extend([
            "-i", voice_file
        ])

        # Scene animation and concatenation
        filters = []

        for i, scene_duration in enumerate(durations):
            filters.append(
                f"[{i}:v]"
                f"zoompan="
                f"z='min(zoom+0.00025,1.06)':"
                f"x='iw/2-(iw/zoom/2)':"
                f"y='ih/2-(ih/zoom/2)':"
                f"d=1:"
                f"s={WIDTH}x{HEIGHT}:"
                f"fps={FPS},"
                f"trim=duration={scene_duration:.3f},"
                f"setpts=PTS-STARTPTS,"
                f"setsar=1,"
                f"format=yuv420p"
                f"[v{i}]"
            )

        video_inputs = "".join(
            f"[v{i}]"
            for i in range(total)
        )

        filters.append(
            f"{video_inputs}"
            f"concat=n={total}:v=1:a=0"
            f"[vout]"
        )

        command.extend([
            "-filter_complex",
            ";".join(filters),

            "-map", "[vout]",
            "-map", f"{audio_index}:a",

            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "27",

            "-pix_fmt", "yuv420p",
            "-r", str(FPS),

            "-c:a", "aac",
            "-b:a", "128k",

            "-t", f"{duration:.3f}",
            "-movflags", "+faststart",

            output_file
        ])

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=900
        )

        if result.returncode != 0:
            raise RuntimeError(
                "FFmpeg ভিডিও তৈরি করতে পারেনি:\n" +
                result.stderr[-3500:]
            )

        if (
            not os.path.isfile(output_file)
            or os.path.getsize(output_file) < 10000
        ):
            raise RuntimeError(
                "তৈরি ভিডিও ফাইল অসম্পূর্ণ"
            )

        return output_file

    finally:
        shutil.rmtree(
            work_dir,
            ignore_errors=True
        )
