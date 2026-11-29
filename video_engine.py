
import os
import re
import math
import glob
import shutil
import random
import subprocess
from PIL import Image, ImageDraw, ImageFont, ImageFilter


# ==========================================
# AUTOTUBE AI - ADVANCED GRAPHICS ENGINE
# ==========================================

WIDTH = 1280
HEIGHT = 720
FPS = 24

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)


# ---------- FONT SYSTEM ----------

def find_bengali_font():
    possible_fonts = [
        "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansBengali[wght].ttf",
        "/usr/share/fonts/truetype/noto/NotoSansBengaliUI-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]

    for path in possible_fonts:
        if os.path.exists(path):
            return path

    matches = glob.glob(
        "/usr/share/fonts/**/*Bengali*.ttf",
        recursive=True
    )

    if matches:
        return matches[0]

    raise RuntimeError(
        "বাংলা ফন্ট পাওয়া যায়নি। Dockerfile-এ fonts-noto-core ইনস্টল করুন।"
    )


FONT_PATH = find_bengali_font()


def get_font(size):
    try:
        return ImageFont.truetype(
            FONT_PATH,
            size,
            layout_engine=ImageFont.Layout.RAQM
        )
    except Exception:
        return ImageFont.truetype(FONT_PATH, size)


# ---------- TEXT UTILITIES ----------

def clean_text(text):
    text = str(text or "")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def split_script(script):
    script = clean_text(script)

    if not script:
        return ["এই বিষয়টি সম্পর্কে আরও জানুন।"]

    sentences = re.split(
        r"(?<=[।!?])\s+",
        script
    )

    sentences = [
        s.strip()
        for s in sentences
        if s.strip()
    ]

    if not sentences:
        sentences = [script]

    # খুব ছোট বাক্য একত্র করা
    combined = []
    temp = ""

    for sentence in sentences:
        if len(temp) < 55:
            temp += " " + sentence
        else:
            if temp.strip():
                combined.append(temp.strip())
            temp = sentence

    if temp.strip():
        combined.append(temp.strip())

    # 12টি দৃশ্যের মধ্যে ভাগ
    if len(combined) > 12:
        group_size = math.ceil(len(combined) / 12)
        result = []

        for i in range(0, len(combined), group_size):
            result.append(
                " ".join(combined[i:i + group_size])
            )

        combined = result

    return combined[:12]


def wrap_text(draw, text, font, max_width):
    words = clean_text(text).split(" ")
    lines = []
    current = ""

    for word in words:
        test = current + " " + word if current else word

        box = draw.textbbox(
            (0, 0),
            test,
            font=font
        )

        if box[2] - box[0] <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    return lines


def draw_centered_text(
    draw,
    text,
    y,
    font,
    fill,
    max_width=950,
    spacing=22
):
    lines = wrap_text(
        draw,
        text,
        font,
        max_width
    )

    for line in lines:
        box = draw.textbbox(
            (0, 0),
            line,
            font=font,
            stroke_width=0
        )

        width = box[2] - box[0]

        x = (WIDTH - width) // 2

        draw.text(
            (x, y),
            line,
            font=font,
            fill=fill,
            stroke_width=1,
            stroke_fill=(10, 15, 35)
        )

        y += box[3] - box[1] + spacing

    return y


# ---------- BACKGROUND DESIGN ----------

PALETTES = [
    ((5, 12, 38), (20, 48, 95), (45, 190, 230)),
    ((18, 8, 43), (57, 25, 100), (180, 90, 255)),
    ((5, 30, 35), (12, 85, 85), (30, 230, 180)),
    ((35, 12, 22), (100, 30, 55), (255, 120, 90)),
    ((8, 18, 45), (30, 45, 110), (100, 160, 255)),
    ((30, 20, 5), (100, 65, 20), (255, 190, 70)),
]


def make_background(index):
    c1, c2, accent = PALETTES[index % len(PALETTES)]

    image = Image.new(
        "RGB",
        (WIDTH, HEIGHT)
    )

    pixels = image.load()

    for y in range(HEIGHT):
        ratio = y / HEIGHT

        for x in range(WIDTH):
            glow = max(
                0,
                1 - math.sqrt(
                    ((x - WIDTH * 0.75) / WIDTH) ** 2 +
                    ((y - HEIGHT * 0.25) / HEIGHT) ** 2
                )
            ) * 0.12

            r = int(
                c1[0] * (1 - ratio) +
                c2[0] * ratio +
                accent[0] * glow
            )

            g = int(
                c1[1] * (1 - ratio) +
                c2[1] * ratio +
                accent[1] * glow
            )

            b = int(
                c1[2] * (1 - ratio) +
                c2[2] * ratio +
                accent[2] * glow
            )

            pixels[x, y] = (
                min(255, r),
                min(255, g),
                min(255, b)
            )

    return image, accent


# ---------- GRAPHICS ELEMENTS ----------

def draw_grid(draw, accent):
    for x in range(0, WIDTH, 55):
        draw.line(
            (x, 0, x, HEIGHT),
            fill=(accent[0] // 5, accent[1] // 5, accent[2] // 5),
            width=1
        )

    for y in range(0, HEIGHT, 55):
        draw.line(
            (0, y, WIDTH, y),
            fill=(accent[0] // 6, accent[1] // 6, accent[2] // 6),
            width=1
        )


def draw_globe(draw, accent, index):
    cx = 1030
    cy = 350
    radius = 175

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
            cx - radius * 0.55,
            cy - radius,
            cx + radius * 0.55,
            cy + radius
        ),
        outline=accent,
        width=3
    )

    draw.ellipse(
        (
            cx - radius,
            cy - radius * 0.42,
            cx + radius,
            cy + radius * 0.42
        ),
        outline=accent,
        width=3
    )

    draw.arc(
        (
            cx - radius,
            cy - radius * 0.75,
            cx + radius,
            cy + radius * 0.75
        ),
        0,
        360,
        fill=accent,
        width=2
    )

    for i in range(8):
        angle = math.radians(index * 20 + i * 45)

        x = cx + math.cos(angle) * radius
        y = cy + math.sin(angle) * radius

        draw.ellipse(
            (x - 5, y - 5, x + 5, y + 5),
            fill=(255, 255, 255)
        )


def draw_radar(draw, accent):
    cx, cy = 1030, 355

    for radius in (65, 115, 165):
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
        (cx, cy, cx + 130, cy - 120),
        fill=(255, 255, 255),
        width=5
    )

    for x, y in [(950, 300), (1100, 400), (1000, 440)]:
        draw.ellipse(
            (x - 9, y - 9, x + 9, y + 9),
            fill=(255, 255, 255)
        )


def draw_infographic(draw, accent, index):
    base_y = 570
    heights = [120, 210, 160, 290, 230, 340]

    for i, height in enumerate(heights):
        x = 770 + i * 65

        draw.rounded_rectangle(
            (
                x,
                base_y - height,
                x + 35,
                base_y
            ),
            radius=12,
            fill=accent
        )

    draw.line(
        (745, base_y, 1190, base_y),
        fill=(220, 230, 255),
        width=3
    )

    draw.line(
        (745, 190, 745, base_y),
        fill=(220, 230, 255),
        width=3
    )


def draw_timeline(draw, accent):
    y = 390

    draw.line(
        (760, y, 1180, y),
        fill=accent,
        width=7
    )

    for i in range(5):
        x = 770 + i * 100

        draw.ellipse(
            (x - 15, y - 15, x + 15, y + 15),
            fill=(255, 255, 255),
            outline=accent,
            width=5
        )

        draw.line(
            (x, y + 20, x, y + 85),
            fill=accent,
            width=3
        )


def draw_tech_panels(draw, accent):
    boxes = [
        (790, 210, 960, 330),
        (990, 210, 1170, 330),
        (790, 365, 960, 485),
        (990, 365, 1170, 485)
    ]

    for i, box in enumerate(boxes):
        draw.rounded_rectangle(
            box,
            radius=20,
            outline=accent,
            width=4,
            fill=(15, 25, 60)
        )

        x1, y1, x2, y2 = box

        draw.ellipse(
            (
                (x1 + x2) // 2 - 20,
                (y1 + y2) // 2 - 20,
                (x1 + x2) // 2 + 20,
                (y1 + y2) // 2 + 20
            ),
            fill=accent
        )


# ---------- SCENE GENERATOR ----------

def create_scene(
    topic,
    text,
    index,
    total,
    output_path
):
    image, accent = make_background(index)

    draw = ImageDraw.Draw(image)

    draw_grid(draw, accent)

    # Decorative glow circles
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)

    gd.ellipse(
        (850, 150, 1250, 550),
        fill=(*accent, 35)
    )

    glow = glow.filter(
        ImageFilter.GaussianBlur(70)
    )

    image = Image.alpha_composite(
        image.convert("RGBA"),
        glow
    ).convert("RGB")

    draw = ImageDraw.Draw(image)

    # Different graphics per scene
    graphics_type = index % 5

    if graphics_type == 0:
        draw_globe(draw, accent, index)

    elif graphics_type == 1:
        draw_radar(draw, accent)

    elif graphics_type == 2:
        draw_infographic(draw, accent, index)

    elif graphics_type == 3:
        draw_timeline(draw, accent)

    else:
        draw_tech_panels(draw, accent)

    # Top branding
    small_font = get_font(23)
    title_font = get_font(43)
    body_font = get_font(39)

    draw.rounded_rectangle(
        (55, 42, 340, 90),
        radius=20,
        fill=(10, 20, 50),
        outline=accent,
        width=2
    )

    draw.text(
        (75, 48),
        "AUTOTUBE AI",
        font=small_font,
        fill=(255, 255, 255)
    )

    # Scene number
    number_font = get_font(30)

    draw.text(
        (1110, 55),
        f"{index + 1:02d}/{total:02d}",
        font=number_font,
        fill=accent
    )

    # Main topic
    draw_centered_text(
        draw,
        topic[:75],
        145,
        title_font,
        (255, 255, 255),
        max_width=1080,
        spacing=15
    )

    # Accent line
    draw.rounded_rectangle(
        (120, 265, 1160, 272),
        radius=4,
        fill=accent
    )

    # Main scene text
    draw_centered_text(
        draw,
        text,
        325,
        body_font,
        (245, 248, 255),
        max_width=1050,
        spacing=25
    )

    # Bottom progress line
    draw.rounded_rectangle(
        (60, 660, 1220, 670),
        radius=5,
        fill=(50, 60, 90)
    )

    progress_width = int(
        1160 * ((index + 1) / total)
    )

    draw.rounded_rectangle(
        (60, 660, 60 + progress_width, 670),
        radius=5,
        fill=accent
    )

    draw.text(
        (60, 680),
        "DOCUMENTARY • BANGLA",
        font=get_font(17),
        fill=(190, 205, 230)
    )

    image.save(
        output_path,
        "PNG",
        optimize=True
    )

    return output_path


# ---------- VIDEO DURATION ----------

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
        check=True
    )

    return max(5.0, float(result.stdout.strip()))


# ---------- MAIN VIDEO CREATOR ----------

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
        raise ValueError("ভিডিওর স্ক্রিপ্ট খালি")

    if not voice_file or not os.path.exists(voice_file):
        raise FileNotFoundError("ভয়েস ফাইল পাওয়া যায়নি")

    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg ইনস্টল করা নেই")

    if not shutil.which("ffprobe"):
        raise RuntimeError("FFprobe পাওয়া যায়নি")

    duration = get_audio_duration(voice_file)

    # ১-২ মিনিটের স্ক্রিপ্ট অনুযায়ী দৃশ্য
    scenes = split_script(script)

    if len(scenes) < 8 and duration >= 45:
        words = script.split()
        target = min(10, max(8, len(scenes) + 2))
        chunk_size = max(1, math.ceil(len(words) / target))

        scenes = [
            " ".join(words[i:i + chunk_size])
            for i in range(0, len(words), chunk_size)
        ]

    total = len(scenes)

    # প্রতিটি দৃশ্যের সময় শব্দের অনুপাতে
    weights = [
        max(1, len(scene.split()))
        for scene in scenes
    ]

    total_weight = sum(weights)

    durations = [
        duration * weight / total_weight
        for weight in weights
    ]

    job_id = os.urandom(5).hex()

    work_dir = os.path.join(
        UPLOAD_DIR,
        "work_" + job_id
    )

    os.makedirs(work_dir, exist_ok=True)

    output_file = os.path.join(
        UPLOAD_DIR,
        "autotube_" + job_id + ".mp4"
    )

    image_files = []

    try:
        # সব দৃশ্যের গ্রাফিক্স তৈরি
        for index, scene_text in enumerate(scenes):
            image_path = os.path.join(
                work_dir,
                f"scene_{index:02d}.png"
            )

            create_scene(
                topic,
                scene_text,
                index,
                total,
                image_path
            )

            image_files.append(image_path)

        # FFmpeg command
        command = ["ffmpeg", "-y"]

        for image_path, scene_duration in zip(
            image_files,
            durations
        ):
            command += [
                "-loop", "1",
                "-framerate", str(FPS),
                "-t", str(scene_duration),
                "-i", image_path
            ]

        audio_index = len(image_files)

        command += [
            "-i", voice_file
        ]

        # Scene filters
        filters = []

        for i, scene_duration in enumerate(durations):
            frames = max(
                1,
                int(scene_duration * FPS)
            )

            filters.append(
                f"[{i}:v]"
                f"zoompan="
                f"z='min(zoom+0.00025,1.06)':"
                f"x='iw/2-(iw/zoom/2)':"
                f"y='ih/2-(ih/zoom/2)':"
                f"d=1:"
                f"s={WIDTH}x{HEIGHT}:"
                f"fps={FPS},"
                f"trim=end_frame={frames},"
                f"setpts=PTS-STARTPTS,"
                f"setsar=1,"
                f"format=yuv420p"
                f"[v{i}]"
            )

        inputs = "".join(
            f"[v{i}]"
            for i in range(total)
        )

        filters.append(
            f"{inputs}concat=n={total}:v=1:a=0[vout]"
        )

        command += [
            "-filter_complex",
            ";".join(filters),

            "-map", "[vout]",
            "-map", f"{audio_index}:a",

            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "26",

            "-pix_fmt", "yuv420p",
            "-r", str(FPS),

            "-c:a", "aac",
            "-b:a", "128k",

            "-t", str(duration),
            "-movflags", "+faststart",

            output_file
        ]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=900
        )

        if result.returncode != 0:
            error = result.stderr[-2500:]

            raise RuntimeError(
                "ভিডিও তৈরি করতে FFmpeg সমস্যা হয়েছে:\n" + error
            )

        if not os.path.exists(output_file):
            raise RuntimeError("ভিডিও ফাইল তৈরি হয়নি")

        if os.path.getsize(output_file) < 10000:
            raise RuntimeError("ভিডিও ফাইল অসম্পূর্ণ")

        return output_file

    finally:
        shutil.rmtree(
            work_dir,
            ignore_errors=True
        )


def download_video(url):
    import requests
    import uuid

    os.makedirs("uploads", exist_ok=True)

    output_path = os.path.join(
        "uploads",
        "source_" + uuid.uuid4().hex + ".mp4"
    )

    max_size = 20 * 1024 * 1024

    try:
        response = requests.get(
            url,
            stream=True,
            timeout=60
        )

        response.raise_for_status()

        total_size = 0

        with open(output_path, "wb") as file:
            for chunk in response.iter_content(
                chunk_size=8192
            ):
                if not chunk:
                    continue

                total_size += len(chunk)

                if total_size > max_size:
                    raise ValueError(
                        "ভিডিও 20 MB সীমা অতিক্রম করেছে"
                    )

                file.write(chunk)

        if total_size == 0:
            raise ValueError("ভিডিও ফাইল খালি")

        return output_path

    except Exception:
        if os.path.exists(output_path):
            os.remove(output_path)

        raise
                
