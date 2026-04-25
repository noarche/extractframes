import re
import subprocess
import math
from pathlib import Path
from PIL import Image

from config import *
from ffmpeg_path import *

VIDEO_EXTENSIONS = ('.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv')


# ---------- Console ----------
class C:
    RED = "\033[91m"
    GREEN = "\033[92m"
    BLUE = "\033[94m"
    YELLOW = "\033[93m"
    PURPLE = "\033[95m"
    END = "\033[0m"


VERBOSE = False


def log(msg, color=C.BLUE, verbose_only=False):
    if verbose_only and not VERBOSE:
        return
    print(f"{color}{msg}{C.END}")


# ---------- Utilities ----------
def clean_input_path(user_input):
    return user_input.strip().strip('"').strip("'")


def run_ffmpeg_command(command):
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=True)
    out, err = process.communicate()
    return out, err


def sanitize_path(path):
    return re.sub(r'[^\w\s-]', '', str(path))


# ---------- Video Info ----------
def format_runtime(h, m, s):
    parts = []
    if h > 0:
        parts.append(f"{h}h")
    if m > 0:
        parts.append(f"{m}m")
    if s > 0:
        parts.append(f"{s}s")
    return "".join(parts) if parts else "0s"


def parse_video_info(video_path):
    cmd = f'ffmpeg -i "{video_path}"'
    _, err = run_ffmpeg_command(cmd)
    text = err.decode()

    duration_str = "0s"
    duration_sec = None

    dur_match = re.search(r"Duration:\s(\d+):(\d+):(\d+)", text)
    if dur_match:
        h, m, s = map(int, dur_match.groups())
        duration_sec = h * 3600 + m * 60 + s
        duration_str = format_runtime(h, m, s)

    res_match = re.search(r",\s(\d{2,5})x(\d{2,5})", text)
    resolution = f"{res_match.group(1)}x{res_match.group(2)}" if res_match else "unknown"

    br_match = re.search(r"bitrate:\s(\d+)\s?kb/s", text)
    bitrate = f"{br_match.group(1)}kbps" if br_match else "unknown"

    return duration_sec, duration_str, resolution, bitrate


# ---------- Frame Extraction ----------
def create_temp_directory(video_name):
    path = Path(f"{sanitize_path(video_name)}_frames")
    path.mkdir(parents=True, exist_ok=True)
    return path


def extract_frames(video_path, num_frames):
    duration, _, _, _ = parse_video_info(video_path)

    if not duration:
        log("Failed to read video duration", C.RED)
        return None

    start = START_OFFSET
    end = duration - END_OFFSET
    total = end - start

    if total <= 0:
        log("Video too short", C.RED)
        return None

    video_name = Path(video_path).stem
    out_dir = create_temp_directory(video_name)

    hwaccel = f"-hwaccel {HWACCEL}" if USE_GPU else ""

    timestamps = [
        start + (i * total / num_frames)
        for i in range(num_frames)
    ]

    for idx, ts in enumerate(timestamps):
        output_file = Path(out_dir) / f"{video_name}_{idx:04d}.jpg"

        cmd = (
            f'ffmpeg {hwaccel} -ss {ts} -i "{video_path}" '
            f'-frames:v 1 -q:v 2 "{output_file}"'
        )

        _, err = run_ffmpeg_command(cmd)

        if VERBOSE and err:
            log(err.decode(), C.YELLOW, True)

    images = list(out_dir.glob("*.jpg"))

    if len(images) == 0:
        log("No frames extracted", C.RED)
        return None

    log(f"Extracted {len(images)} frames → {out_dir}", C.GREEN)
    return out_dir


# ---------- Stitching ----------
def stitch_images(image_dir, video_path):
    images = sorted(list(Path(image_dir).glob("*.jpg")))

    if not images:
        log("No images to stitch", C.RED)
        return

    grid_size = int(math.ceil(len(images) ** 0.5))

    imgs = [Image.open(img) for img in images]

    min_w = min(i.width for i in imgs)
    min_h = min(i.height for i in imgs)
    imgs = [i.resize((min_w, min_h)) for i in imgs]

    canvas = Image.new("RGB", (min_w * grid_size, min_h * grid_size))

    for idx, img in enumerate(imgs):
        x = (idx % grid_size) * min_w
        y = (idx // grid_size) * min_h
        canvas.paste(img, (x, y))

    canvas.thumbnail((FINAL_MAX_SIZE, FINAL_MAX_SIZE))

    # Metadata
    _, runtime_str, resolution, bitrate = parse_video_info(video_path)

    out_dir = Path("./generatedPreviews")
    out_dir.mkdir(exist_ok=True)

    original = sanitize_path(Path(video_path).stem)
    filename = f"{runtime_str}.{original}.{resolution}.{bitrate}.webp"

    output_path = out_dir / filename
    canvas.save(output_path, "WEBP", quality=IMAGE_QUALITY)

    log(f"Saved → {output_path}", C.GREEN)


# ---------- Processing ----------
def process_video(video_path, num_frames):
    log(f"Processing → {video_path}", C.YELLOW)
    out_dir = extract_frames(video_path, num_frames)
    if out_dir:
        stitch_images(out_dir, video_path)


def process_directory(directory, num_frames):
    videos = [f for f in Path(directory).rglob("*") if f.suffix.lower() in VIDEO_EXTENSIONS]

    if not videos:
        log("No videos found", C.RED)
        return

    log(f"{len(videos)} video(s)", C.BLUE)

    for v in videos:
        process_video(v, num_frames)


# ---------- Main ----------
def main():
    global VERBOSE

    while True:
        print(f"\n{C.PURPLE}Enter video file or directory (q to quit){C.END}")
        user_input = input("> ")

        if user_input.lower().strip() in ["q", "quit", "exit"]:
            print(f"{C.GREEN}Goodbye 👋{C.END}")
            break

        path = Path(clean_input_path(user_input))

        if not path.exists():
            log("Path does not exist", C.RED)
            continue

        try:
            num_frames = input(f"{C.PURPLE}Frames (default {DEFAULT_FRAMES}): {C.END}").strip()
            num_frames = int(num_frames) if num_frames else DEFAULT_FRAMES
        except ValueError:
            log("Invalid number, using default", C.YELLOW)
            num_frames = DEFAULT_FRAMES

        verbose_input = input(f"{C.PURPLE}Verbose? (y/n): {C.END}").strip().lower()
        VERBOSE = verbose_input in ["y", "yes"]

        if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS:
            process_video(path, num_frames)

        elif path.is_dir():
            process_directory(path, num_frames)

        else:
            log("Unsupported file type", C.RED)
            continue

        again = input(f"\n{C.GREEN}Process another? (y/n): {C.END}").strip().lower()
        if again not in ["y", "yes"]:
            print(f"{C.GREEN}Done ✔{C.END}")
            break


if __name__ == "__main__":
    main()