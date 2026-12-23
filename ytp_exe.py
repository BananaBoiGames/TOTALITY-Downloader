import hashlib
import importlib.util
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
import webbrowser
import tkinter as tk
from tkinter import messagebox
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote, urlparse

BG, CARD, ACCENT, MUTED, LINE = "#0f0f12", "#1c1c22", "#FE0032", "#8b8b96", "#a5a5b0"
BAR_RED = "#F72A56"
TEMP_PREFIX = "totality-temp-"
MAX_PICTURE_SECONDS = 60
REPO_URL = "https://github.com/BananaBoiGames/TOTALITY-Downloader"
HOVER_GRAY = "#2a2a33"
HIDE_CONSOLE = 0x08000000

WIDTH, HEIGHT = 480, 580
SITES = {"YouTube": ("youtube.com", "youtu.be"),
         "Twitter": ("twitter.com", "x.com", "fxtwitter.com", "vxtwitter.com", "fixupx.com", "fixvx.com"),
         "TikTok": ("tiktok.com",), "SoundCloud": ("soundcloud.com",),
         "Spotify": ("open.spotify.com", "spotify.link")}
SPOTIFY_LABEL = "Spotify\n(EXPERIMENTAL)"
SITE_COLORS = {"YouTube": "#FE0032", "Twitter": "#4A4A52", "TikTok": "#25F4EE",
               "SoundCloud": "#FE4000", "Spotify": "#1ED760"}
AUDIO_TYPES = {"MP3": "mp3", "OGG": "vorbis", "WAV": "wav", "FLAC": "flac"}
VIDEO_TYPES = {"YouTube": ["MP4", "WEBM", "MOV", "MKV", "Thumbnail (JPG)", "Thumbnail (PNG)"],
               "Twitter": ["MP4", "MKV", "MOV"], "TikTok": ["MP4", "MKV", "MOV"]}
CLIP_TYPES = ["MP4", "GIF"]
GIF_TYPES = ["GIF", "Single frames", "WEBP"]
ART_TYPES = ["JPG", "PNG"]
PICTURE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")
FONT = "YT2MP3 Condensed"


def find_file(filename):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / filename


FONT_PATH = find_file("Adult-Swim-Font.ttf")


def add_font():
    if os.name != "nt" or not FONT_PATH.exists():
        return
    try:
        import ctypes
        ctypes.windll.gdi32.AddFontResourceExW(str(FONT_PATH), 0x10, 0)
    except OSError:
        pass


def deno_location():
    app_data = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    return app_data / "TOTALITY" / "runtime" / "deno.exe"


def deno_runs(path):
    try:
        result = subprocess.run([str(path), "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=60, creationflags=HIDE_CONSOLE if os.name == "nt" else 0)
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        return True
    except Exception:
        return False


def write_log(text):
    try:
        folder = deno_location().parent.parent
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "log.txt"
        if path.exists() and path.stat().st_size > 200000:
            path.unlink()
        with open(path, "a", encoding="utf-8") as log:
            log.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n" + text.strip() + "\n\n")
    except OSError:
        pass


def get_deno(report_progress):
    import zipfile

    target = deno_location()
    if target.is_file():
        if deno_runs(target):
            report_progress(1.0)
            return target
        target.unlink(missing_ok=True)

    machine = os.environ.get("PROCESSOR_ARCHITEW6432", os.environ.get("PROCESSOR_ARCHITECTURE", "")).upper()
    arch = "aarch64" if machine in ("ARM64", "AARCH64") else "x86_64"
    url = f"https://github.com/denoland/deno/releases/latest/download/deno-{arch}-pc-windows-msvc.zip"

    target.parent.mkdir(parents=True, exist_ok=True)
    archive = target.parent / "deno_download.zip"
    temporary = target.with_suffix(".tmp")

    try:
        request = urllib.request.Request(url + ".sha256sum", headers={"User-Agent": "TOTALITY"})
        with urllib.request.urlopen(request, timeout=30) as response:
            found = re.search(r"\b[A-Fa-f0-9]{64}\b", response.read().decode("utf-8", "replace"))
        if not found:
            raise RuntimeError("Couldn't check the Deno download.")
        expected = found[0].lower()

        digest = hashlib.sha256()
        request = urllib.request.Request(url, headers={"User-Agent": "TOTALITY"})
        with urllib.request.urlopen(request, timeout=30) as response, open(archive, "wb") as output:
            total = int(response.headers.get("Content-Length", 0))
            received = 0
            while True:
                chunk = response.read(1024 * 256)
                if not chunk:
                    break
                output.write(chunk)
                digest.update(chunk)
                received += len(chunk)
                if total:
                    report_progress(min(received / total, 1.0))
        if digest.hexdigest() != expected:
            raise RuntimeError("The Deno download was damaged. Please try again.")

        with zipfile.ZipFile(archive) as package:
            name = next((n for n in package.namelist() if n.lower().endswith("deno.exe")), None)
            if not name:
                raise RuntimeError("The Deno download did not contain deno.exe.")
            with package.open(name) as source, open(temporary, "wb") as output:
                shutil.copyfileobj(source, output)

        temporary.replace(target)
        if not deno_runs(target):
            target.unlink(missing_ok=True)
            raise RuntimeError("The downloaded Deno runtime could not be started.")
        report_progress(1.0)
        return target
    finally:
        archive.unlink(missing_ok=True)
        temporary.unlink(missing_ok=True)


def main():
    try:
        import customtkinter
        import imageio_ffmpeg
        import yt_dlp
        import PIL
    except Exception as error:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("TOTALITY", "A Python component is missing from this build. "
                             "Please rebuild the EXE with the provided build command.\n\n" + str(error))
        root.destroy()
        return

    root = tk.Tk()
    root.title("TOTALITY")
    root.configure(bg=BG)
    x = (root.winfo_screenwidth() - WIDTH) // 2
    y = (root.winfo_screenheight() - HEIGHT) // 2
    root.geometry(f"{WIDTH}x{HEIGHT}+{x}+{y}")
    root.resizable(False, False)
    try:
        if os.name == "nt":
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TOTALITY.Downloader")
            root.iconbitmap(default=str(find_file("icon.ico")))
    except (OSError, tk.TclError):
        pass

    setup = tk.Frame(root, bg=BG)
    setup.place(relx=0.5, rely=0.5, anchor="center")
    title = tk.Label(setup, text="Checking required components...", bg=BG, fg="white", font=("Arial", 12))
    title.pack(pady=(0, 12))
    bar = tk.Canvas(setup, width=300, height=16, bg=CARD, highlightthickness=1, highlightbackground=LINE)
    bar.pack()
    fill = bar.create_rectangle(0, 0, 0, 16, fill=BAR_RED, width=0)
    status = {"progress": 0.0, "done": False, "error": None, "path": None}

    def update_progress(value):
        status["progress"] = value

    def prepare():
        try:
            bundled = find_file("deno.exe")
            status["path"] = bundled if bundled.exists() else get_deno(update_progress)
        except Exception as error:
            status["error"] = str(error)
        finally:
            status["done"] = True

    worker = threading.Thread(target=prepare, daemon=True)
    worker.start()

    def poll():
        progress = status["progress"]
        bar.coords(fill, 0, 0, 300 * progress, 16)
        if not status["done"]:
            if progress == 0 and not deno_location().exists():
                title.configure(text="Downloading required YouTube component...")
            else:
                title.configure(text=f"Preparing application... {progress:.0%}")
            root.after(100, poll)
            return
        setup.destroy()
        if status["error"]:
            write_log("Deno setup failed: " + status["error"])
            run_app(root, None, "YouTube needs a component that couldn't be downloaded. Other sites still work.")
        else:
            run_app(root, status["path"])

    poll()
    root.mainloop()


def resolve_spotify(url):
    if url.startswith("spotify:track:"):
        return "https://open.spotify.com/track/" + url.split(":")[-1]
    host = urlparse(url if "://" in url else "https://" + url).hostname or ""
    if host == "spotify.link" or host.endswith(".spotify.link"):
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.geturl()
    return url


def spotify_info(url):
    track = re.search(r"/track/([A-Za-z0-9]+)", resolve_spotify(url))
    if not track:
        raise ValueError("Paste a link to a single Spotify song. Albums and playlists don't work yet.")
    request = urllib.request.Request(f"https://open.spotify.com/embed/track/{track[1]}",
                                     headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        page = response.read().decode("utf-8")
    try:
        data = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.DOTALL)[1]
        song = json.loads(data)["props"]["pageProps"]["state"]["data"]["entity"]
        name = song.get("name") or song["title"]
        artists = " ".join(a["name"] for a in song["artists"])
    except (TypeError, KeyError, ValueError):
        raise ValueError("Couldn't read that Spotify page. Spotify may have changed it.")
    return name, artists, (song.get("duration") or 0) / 1000


def spotify_art(url):
    track = re.search(r"/track/([A-Za-z0-9]+)", resolve_spotify(url))
    if not track:
        raise ValueError("Paste a link to a single Spotify song. Albums and playlists don't work yet.")
    song_link = quote(f"https://open.spotify.com/track/{track[1]}", safe="")
    request = urllib.request.Request(f"https://open.spotify.com/oembed?url={song_link}",
                                     headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        info = json.loads(response.read().decode("utf-8"))
    small = info.get("thumbnail_url")
    if not small:
        raise ValueError("Spotify has no album art for that song.")
    start = small.find("ab67616d0000")
    candidates = [small]
    if start != -1:
        front, rest = small[:start + 12], small[start + 16:]
        candidates = [front + "82c1" + rest, front + "b273" + rest, small]
    for address in candidates:
        try:
            request = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=20) as response:
                return info.get("title") or "Album art", response.read()
        except (URLError, OSError):
            continue
    raise ValueError("Couldn't download the album art.")


def pick_youtube_match(results, name, length):
    unwanted_words = ("live", "cover", "remix", "karaoke", "sped up", "slowed", "reverb", "8d", "instrumental")
    wanted = name.lower()

    def score(result):
        title = (result.get("title") or "").lower()
        gap = abs((result.get("duration") or 0) - length)
        unwanted = sum(1 for word in unwanted_words
                       if re.search(rf"\b{re.escape(word)}\b", title) and word not in wanted)
        channel = result.get("channel") or result.get("uploader") or ""
        official = 0 if channel.endswith("- Topic") or "official audio" in title else 1
        return unwanted, gap > 5, official, gap

    return min(results, key=score)["url"]


running_processes = []


def run_ffmpeg(command, duration=None, on_progress=None):
    flags = {"creationflags": HIDE_CONSOLE} if os.name == "nt" else {}
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, errors="replace", **flags)
    running_processes.append(process)
    messages = []
    try:
        for line in process.stdout:
            if re.match(r"^\w+=", line):
                if line.startswith("out_time_us=") and duration and on_progress:
                    try:
                        on_progress(min(int(line.split("=")[1]) / 1000000 / duration, 1.0))
                    except ValueError:
                        pass
            else:
                messages.append(line)
        process.wait()
    finally:
        running_processes.remove(process)
    return process.returncode, "".join(messages)


def stop_ffmpeg():
    for process in list(running_processes):
        process.kill()


def read_duration(info):
    found = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", info)
    return int(found[1]) * 3600 + int(found[2]) * 60 + float(found[3]) if found else None


def convert_picture(ffmpeg, source, target):
    if source.suffix.lower() == target.suffix.lower():
        shutil.copyfile(source, target)
        return
    quality = ["-q:v", "1"] if target.suffix == ".jpg" else []
    code, text = run_ffmpeg([ffmpeg, "-y", "-loglevel", "error", "-i", str(source), *quality, str(target)])
    if code != 0:
        raise RuntimeError("Converting failed: " + text.strip()[-300:])


def convert_file(ffmpeg, source, target, on_progress=None):
    code, info = run_ffmpeg([ffmpeg, "-hide_banner", "-i", str(source)])
    video = re.search(r"Video: (\w+)", info)
    audio = re.search(r"Audio: (\w+)", info)
    video, audio = video and video[1], audio and audio[1]
    length = read_duration(info)
    frame_rate = re.search(r"(\d+(?:\.\d+)?) fps", info)
    frame_rate = float(frame_rate[1]) if frame_rate else None
    kind = target.suffix[1:].upper()

    if kind in ("PNG", "GIF", "WEBP") and length and length > MAX_PICTURE_SECONDS:
        raise ValueError(f"GIF, single frames and WEBP are limited to {MAX_PICTURE_SECONDS} seconds. "
                         "Use Clips to cut a shorter piece.")

    if kind == "PNG":
        target.mkdir()
        target, args = target / "frame_%05d.png", ["-fps_mode", "passthrough", "-an"]
    elif kind == "GIF":
        limit = "fps=30," if frame_rate and frame_rate > 30 else ""
        args = ["-vf", limit + "split[a][b];[a]palettegen[p];[b][p]paletteuse", "-loop", "0", "-an"]
    elif kind == "WEBP":
        args = ["-c:v", "libwebp_anim", "-lossless", "1", "-loop", "0", "-an"]
    elif kind == "MKV":
        args = ["-c", "copy"]
    elif kind == "WEBM":
        args = ["-c:v", "copy"] if video in ("vp8", "vp9", "av1") else [
            "-c:v", "libvpx-vp9", "-crf", "24", "-b:v", "0", "-row-mt", "1"]
        args += ["-c:a", "copy"] if audio in ("opus", "vorbis") else ["-c:a", "libopus", "-b:a", "192k"]
    else:
        args = ["-c:v", "copy"] if video in ("h264", "hevc") else [
            "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2"]
        args += ["-c:a", "copy"] if audio == "aac" else ["-c:a", "aac", "-b:a", "256k"]

    command = [ffmpeg, "-y", "-loglevel", "error", "-progress", "pipe:1", "-nostats",
               "-i", str(source), *args, str(target)]
    code, text = run_ffmpeg(command, length, on_progress)
    if code != 0:
        raise RuntimeError("Converting failed: " + text.strip()[-300:])


def to_seconds(text):
    total = 0.0
    for part in text.strip().split(":"):
        total = total * 60 + float(part)
    if not math.isfinite(total) or total < 0:
        raise ValueError("bad time")
    return total


def sweep_old_temp_folders(folder):
    try:
        for item in Path(folder).glob(TEMP_PREFIX + "*"):
            if item.is_dir() and time.time() - item.stat().st_mtime > 86400:
                shutil.rmtree(item, ignore_errors=True)
    except OSError:
        pass


def clock_text(seconds):
    minutes, rest = divmod(int(seconds), 60)
    return f"{minutes}:{rest:02d}"


def version_numbers(text):
    return tuple(int(part) for part in re.findall(r"\d+", text))


def run_app(root, deno_file, startup_message=""):
    import customtkinter as ctk
    import imageio_ffmpeg
    import yt_dlp
    from tkinter import filedialog
    from PIL import Image, ImageSequence
    from yt_dlp.version import __version__ as bundled_ytdlp

    has_ejs = importlib.util.find_spec("yt_dlp_ejs") is not None

    def load_gifs(*names):
        loaded, box = {}, None
        for name in names:
            path = find_file(name)
            loaded[name] = []
            if not path.exists():
                continue
            with Image.open(path) as gif:
                for frame in ImageSequence.Iterator(gif):
                    picture = frame.convert("RGBA")
                    loaded[name].append((picture, frame.info.get("duration") or 40))
                    edges = picture.getchannel("A").getbbox()
                    if edges:
                        box = edges if box is None else (min(box[0], edges[0]), min(box[1], edges[1]),
                                                         max(box[2], edges[2]), max(box[3], edges[3]))
        if box is None:
            return {name: [] for name in names}
        return {name: [(ctk.CTkImage(dark_image=picture.crop(box), light_image=picture.crop(box), size=(80, 80)), delay)
                       for picture, delay in frames] for name, frames in loaded.items()}

    ctk.deactivate_automatic_dpi_awareness()
    ctk.set_appearance_mode("dark")

    class App(ctk.CTkFrame):
        def __init__(self, root):
            super().__init__(root, fg_color=BG, corner_radius=0)
            downloads = Path.home() / "Downloads"
            self.folder = downloads if downloads.is_dir() else Path.home()
            self.message = (startup_message, ACCENT) if startup_message else ("", MUTED)
            self.progress = 0.0
            self.is_busy = False
            self.last_drawn = {}
            self.deno_file = deno_file
            self.cancel_flag = threading.Event()
            self.worker = None
            self.art_job = False
            self.item_number, self.item_total = 1, 1

            self.site, self.extension = "YouTube", ".MP3"
            self.title_label = ctk.CTkLabel(self, text="YouTube -> .MP3", font=(FONT, 34))
            self.title_label.pack(pady=(44, 14))
            self.site_tabs = ctk.CTkSegmentedButton(
                self, values=["YouTube", "Twitter", "TikTok", "SoundCloud", SPOTIFY_LABEL], width=440, height=44,
                dynamic_resizing=False, corner_radius=0, border_width=1, font=(FONT, 13), fg_color=LINE,
                unselected_color=CARD, unselected_hover_color=HOVER_GRAY, selected_color=ACCENT,
                selected_hover_color=ACCENT, command=self.pick_site)
            self.site_tabs.set("YouTube")
            self.site_tabs.pack(pady=(0, 10))
            self.list_tabs = ctk.CTkSegmentedButton(
                self, values=["Single video", "Playlist (EXPERIMENTAL)"], width=280, height=26,
                dynamic_resizing=False,
                corner_radius=0, border_width=1, font=(FONT, 13), fg_color=LINE, unselected_color=CARD,
                unselected_hover_color=HOVER_GRAY, selected_color=ACCENT, selected_hover_color=ACCENT,
                command=self.pick_list_tab)
            self.list_tabs.set("Single video")
            self.list_tabs.pack(pady=(0, 14))
            self.is_playlist = False
            self.saved_count, self.counter_text = 0, ""
            self.link_box = ctk.CTkEntry(self, width=400, height=46, corner_radius=0, border_width=1,
                                     border_color=LINE, fg_color=CARD, font=(FONT, 16),
                                     placeholder_text="Paste a YouTube link")
            self.link_box.pack()
            self.link_box.bind("<Return>", lambda _: self.start_download())

            row = ctk.CTkFrame(self, fg_color="transparent")
            row.pack(pady=14)
            style = {"width": 194, "height": 44, "corner_radius": 0, "border_width": 1,
                     "border_color": LINE, "font": (FONT, 18)}
            self.folder_button = ctk.CTkButton(row, text="Choose folder", fg_color=CARD, hover_color=HOVER_GRAY,
                                               command=self.choose_folder, **style)
            self.folder_button.pack(side="left", padx=(0, 12))
            self.download_button = ctk.CTkButton(row, text="Download", fg_color=ACCENT, hover_color=ACCENT,
                                        command=self.press_download, **style)
            self.download_button.pack(side="left")

            self.wants_video = False
            self.option_row = picks = ctk.CTkFrame(self, fg_color="transparent")
            picks.pack(pady=(0, 8))
            self.mode_tabs = ctk.CTkSegmentedButton(
                picks, values=["Audio", "Video", "Clips"], width=180, height=26, dynamic_resizing=False,
                corner_radius=0, border_width=1, font=(FONT, 13), fg_color=LINE, unselected_color=CARD,
                unselected_hover_color=HOVER_GRAY, selected_color=ACCENT, selected_hover_color=ACCENT,
                command=self.pick_mode)
            self.mode_tabs.set("Audio")
            self.mode_tabs.pack(side="left", padx=(7, 50))
            box = ctk.CTkFrame(picks, fg_color=LINE, corner_radius=0)
            box.pack(side="left", padx=(0, 31))
            self.type_menu = ctk.CTkOptionMenu(
                box, values=list(AUDIO_TYPES), width=130, height=26, corner_radius=0, fg_color=CARD,
                button_color=CARD, button_hover_color=CARD, font=(FONT, 13), dropdown_font=(FONT, 14),
                dropdown_fg_color=CARD, dropdown_hover_color=ACCENT, command=self.pick_type)
            self.type_menu.pack(padx=1, pady=1)

            self.time_row = ctk.CTkFrame(self, fg_color="transparent")
            boxes = []
            for label in ("Start", "End"):
                ctk.CTkLabel(self.time_row, text=label, font=(FONT, 14)).pack(side="left", padx=(12, 6))
                boxes.append(ctk.CTkEntry(self.time_row, width=80, height=26, corner_radius=0, border_width=1,
                                          border_color=LINE, fg_color=CARD, font=(FONT, 13),
                                          placeholder_text="0:00"))
                boxes[-1].pack(side="left")
            self.start_box, self.end_box = boxes
            self.clipping, self.clip_range, self.clip_seconds = False, None, None

            self.path_label = ctk.CTkLabel(self, text="", text_color=MUTED, font=(FONT, 14))
            self.path_label.pack()
            self.progress_bar = ctk.CTkProgressBar(self, width=400, height=10, corner_radius=0, border_width=1,
                                          border_color=LINE, fg_color=CARD, progress_color=BAR_RED)
            self.progress_bar.pack(pady=10)
            self.status_label = ctk.CTkLabel(self, text="", wraplength=420, font=(FONT, 15))
            self.status_label.pack()
            pictures = load_gifs("piz1.gif", "piz2.gif")
            self.idle, self.working = pictures["piz1.gif"], pictures["piz2.gif"]
            self.sprite = ctk.CTkLabel(self, text="", width=80, height=80, cursor="hand2")
            self.sprite.bind("<Button-1>", self.open_repo)
            x, y, corner = random.choice(
                [(0, 0, "nw"), (1, 0, "ne"), (0, 1, "sw"), (1, 1, "se")])
            self.sprite.place(relx=x, rely=y, anchor=corner)
            self.frame_number, self.current_frames = 0, None
            self.play_sprite()
            self.keep_updating()
            threading.Thread(target=self.check_for_update, daemon=True).start()

        def clear_inputs(self):
            for box in (self.link_box, self.start_box, self.end_box):
                if box.get():
                    box.delete(0, "end")
            self.message, self.progress = ("", MUTED), 0.0
            self.focus()

        def pick_list_tab(self, value):
            self.is_playlist = value.startswith("Playlist")
            self.clear_inputs()
            self.link_box.configure(placeholder_text=self.link_hint())
            self.recolor()

        def link_hint(self):
            if self.mode_tabs.get() == "Clips":
                return "Paste a YouTube clip or video link" if self.site == "YouTube" else "Paste a TikTok video link"
            if self.site == "Twitter":
                return "Paste a Twitter / X video link"
            if self.site == "Spotify":
                return "Paste a Spotify song link"
            return f"Paste a {self.site} {'playlist ' if self.is_playlist else ''}link"

        def update_title(self):
            ending = {"Clips": "CLIP", "Art": "ART"}.get(self.mode_tabs.get(), self.extension)
            self.title_label.configure(text=f"{self.site} -> {ending}")

        def pick_site(self, value):
            self.clear_inputs()
            self.site = "Spotify" if value == SPOTIFY_LABEL else value
            single = "Single audio" if self.site in ("SoundCloud", "Spotify") else "Single video"
            self.list_tabs.configure(values=[single, "Playlist (EXPERIMENTAL)"])
            self.list_tabs.set(single)
            self.pick_list_tab(single)
            third = {"YouTube": "Clips", "TikTok": "Clips", "SoundCloud": "Art", "Spotify": "Art"}.get(self.site, "GIF")
            kind = self.mode_tabs.get()
            if kind == "Art":
                kind = "Art" if third == "Art" else "Audio"
            elif kind in ("Clips", "GIF"):
                kind = third if self.site in VIDEO_TYPES else "Audio"
            elif kind == "Video" and self.site not in VIDEO_TYPES:
                kind = "Audio"
            self.mode_tabs.configure(values=["Audio", "Video", third])
            self.mode_tabs.set(kind)
            self.pick_mode(self.mode_tabs.get())
            self.recolor()

        def pick_mode(self, value):
            self.clear_inputs()
            self.wants_video = value in ("Video", "GIF", "Clips")
            choices = {"Audio": list(AUDIO_TYPES), "Video": VIDEO_TYPES.get(self.site),
                       "GIF": GIF_TYPES, "Clips": CLIP_TYPES, "Art": ART_TYPES}[value]
            self.type_menu.configure(values=choices)
            if self.type_menu.get() not in choices:
                self.type_menu.set(choices[0])
            self.pick_type(self.type_menu.get())
            if value == "Clips":
                if self.is_playlist:
                    self.list_tabs.set("Single video")
                    self.pick_list_tab("Single video")
                self.time_row.pack(after=self.option_row, pady=(0, 8))
            else:
                self.time_row.pack_forget()
            self.link_box.configure(placeholder_text=self.link_hint())
            self.recolor()

        def recolor(self):
            color = SITE_COLORS[self.site]
            text = "#0f0f12" if self.site in ("Spotify", "TikTok") else "white"
            toggle_color, toggle_text = (BAR_RED, "white") if self.site == "TikTok" else (color, text)
            groups = ((self.site_tabs, color, text), (self.list_tabs, toggle_color, toggle_text),
                      (self.mode_tabs, toggle_color, toggle_text))
            for tabs, tab_color, tab_text in groups:
                tabs.configure(selected_color=tab_color, selected_hover_color=tab_color)
                for button in getattr(tabs, "_buttons_dict", {}).values():
                    chosen = button.cget("text") == tabs.get()
                    button.configure(text_color=tab_text if chosen else "white",
                                     text_color_disabled=tab_text if chosen else "#8b8b96")
            self.download_button.configure(fg_color=color, hover_color=color, text_color=text)
            self.progress_bar.configure(progress_color=BAR_RED if self.site == "YouTube" else color)
            self.type_menu.configure(dropdown_hover_color=color)

        def pick_type(self, value):
            if value == "Single frames":
                self.extension = ".PNG"
            elif value.startswith("Thumbnail"):
                self.extension = "." + value[-4:-1]
            else:
                self.extension = "." + value
            self.message, self.progress = ("", MUTED), 0.0
            self.update_title()

        def open_repo(self, event=None):
            webbrowser.open(REPO_URL)

        def wants_art(self):
            return self.mode_tabs.get() == "Art" or self.type_menu.get().startswith("Thumbnail")

        def play_sprite(self):
            frames = self.working if self.is_busy else self.idle
            if frames is not self.current_frames:
                self.current_frames, self.frame_number = frames, 0
            delay = 100
            if frames:
                image, delay = frames[self.frame_number % len(frames)]
                self.sprite.configure(image=image)
                self.frame_number += 1
            self.after(delay, self.play_sprite)

        def choose_folder(self):
            picked = filedialog.askdirectory(initialdir=self.folder)
            if picked:
                self.folder = Path(picked)

        def set_if_changed(self, widget, **values):
            if self.last_drawn.get(widget) != values:
                widget.configure(**values)
                self.last_drawn[widget] = values

        def keep_updating(self):
            path = str(self.folder)
            self.set_if_changed(self.path_label,
                               text="Saving to " + (path if len(path) < 50 else "..." + path[-47:]))
            self.set_if_changed(self.status_label, text=self.message[0], text_color=self.message[1])
            if self.progress_bar.get() != self.progress:
                self.progress_bar.set(self.progress)
            state = "disabled" if self.is_busy else "normal"
            self.set_if_changed(self.download_button, text="Cancel" if self.is_busy else "Download")
            self.set_if_changed(self.folder_button, state=state)
            no_playlists = self.site in ("Twitter", "TikTok", "Spotify") or self.mode_tabs.get() == "Clips"
            self.set_if_changed(self.list_tabs, state="disabled" if self.is_busy or no_playlists else "normal")
            self.set_if_changed(self.site_tabs, state=state)
            self.set_if_changed(self.type_menu, state=state)
            sites = {"Audio": SITES, "Video": VIDEO_TYPES, "GIF": ("Twitter",), "Clips": ("YouTube", "TikTok"),
                     "Art": ("SoundCloud", "Spotify")}
            for kind, button in getattr(self.mode_tabs, "_buttons_dict", {}).items():
                allowed = not self.is_busy and self.site in sites[kind]
                self.set_if_changed(button, state="normal" if allowed else "disabled")
            self.after(100, self.keep_updating)

        def press_download(self):
            if self.is_busy:
                self.cancel_flag.set()
                stop_ffmpeg()
                self.message = ("Cancelling...", MUTED)
            else:
                self.start_download()

        def start_download(self):
            url = self.link_box.get().strip()
            if self.is_busy:
                return
            parsed = urlparse(url if "://" in url else "https://" + url)
            host = parsed.hostname or ""
            spotify_uri = self.site == "Spotify" and url.startswith("spotify:track:")
            if not spotify_uri and not any(host == d or host.endswith("." + d) for d in SITES[self.site]):
                self.message = (f"Please paste a {self.site} link.", ACCENT)
                return
            if self.site == "Twitter" and host not in ("twitter.com", "x.com", "mobile.twitter.com"):
                url = parsed._replace(netloc="twitter.com").geturl()
            if self.is_playlist and ("list=" if self.site == "YouTube" else "/sets/") not in url:
                self.message = ("That link isn't a playlist.", ACCENT)
                return
            self.clipping, self.clip_range = self.mode_tabs.get() == "Clips", None
            if self.clipping and "/clip/" not in url:
                try:
                    self.clip_range = (to_seconds(self.start_box.get() or "0"), to_seconds(self.end_box.get()))
                except ValueError:
                    self.message = ("Type a start and end time like 1:23." if self.site == "TikTok"
                                    else "Paste a clip link, or type a start and end time like 1:23.", ACCENT)
                    return
                if self.clip_range[1] <= self.clip_range[0]:
                    self.message = ("The end time must be after the start time.", ACCENT)
                    return
                if self.clip_range[1] - self.clip_range[0] > 30:
                    self.message = ("Clips can be up to 30 seconds.", ACCENT)
                    return
            self.clip_seconds = None
            self.art_job = self.wants_art()
            self.cancel_flag.clear()
            self.saved_count, self.counter_text = 0, ""
            self.is_busy, self.progress = True, 0.0
            self.message = ("Starting...", MUTED)
            self.worker = threading.Thread(target=self.run_download, args=(url, self.folder), daemon=True)
            self.worker.start()

        def check_for_update(self):
            try:
                request = urllib.request.Request("https://pypi.org/pypi/yt-dlp/json", headers={"User-Agent": "TOTALITY"})
                with urllib.request.urlopen(request, timeout=15) as response:
                    latest = json.load(response)["info"]["version"]
            except Exception:
                return
            if version_numbers(latest) > version_numbers(bundled_ytdlp) and not self.message[0]:
                self.message = (f"A newer yt-dlp ({latest}) is out. Rebuild TOTALITY to keep downloads working.", MUTED)

        def on_progress(self, data):
            if self.cancel_flag.is_set():
                raise yt_dlp.utils.DownloadCancelled()
            info = data.get("info_dict", {})
            index, count = self.item_number, self.item_total
            if self.is_playlist and info.get("playlist_autonumber") and info.get("n_entries"):
                index, count = info["playlist_autonumber"], info["n_entries"]
            self.counter_text = f" {index} of {count}" if count > 1 else ""
            share = 0.5 if self.wants_video else 1.0
            if data["status"] == "downloading":
                total = data.get("total_bytes") or data.get("total_bytes_estimate")
                part = min(data["downloaded_bytes"] / total, 1.0) if total else 0
                self.progress = (index - 1 + part * share) / count
                self.message = (f"Downloading{self.counter_text}...", MUTED)
            elif data["status"] == "finished":
                self.progress = (index - 1 + share) / count
                self.message = (f"Converting{self.counter_text} to {self.extension}...", MUTED)

        def on_converted(self, data):
            if data["status"] == "finished" and data["postprocessor"] == "ExtractAudio":
                self.saved_count += 1

        def new_temp(self, folder):
            return tempfile.TemporaryDirectory(prefix=TEMP_PREFIX, dir=folder, ignore_cleanup_errors=True)

        def js_options(self):
            if self.deno_file is None:
                return {}
            options = {"js_runtimes": {"deno": {"path": str(self.deno_file)}}}
            if not has_ejs:
                options["remote_components"] = ["ejs:github"]
            return options

        def run_ytdlp(self, options, url):
            with yt_dlp.YoutubeDL(options) as ydl:
                return ydl.download([url])

        def stop_if_cancelled(self):
            if self.cancel_flag.is_set():
                raise yt_dlp.utils.DownloadCancelled()

        def run_download(self, url, folder):
            try:
                sweep_old_temp_folders(folder)
                if self.site == "YouTube" and self.deno_file is None:
                    self.message = ("Getting the YouTube component...", MUTED)
                    try:
                        self.deno_file = get_deno(lambda value: None)
                    except Exception:
                        raise ValueError("YouTube needs a component that couldn't be downloaded. "
                                         "Check your internet and try again.")
                self.saved_count = 0
                self.item_number, self.item_total = 1, 1
                if self.art_job:
                    self.download_art(url, folder)
                else:
                    self.download_media(url, folder)
            except Exception as error:
                if self.cancel_flag.is_set() or isinstance(error, yt_dlp.utils.DownloadCancelled):
                    self.message = ("Cancelled.", MUTED)
                else:
                    write_log(traceback.format_exc())
                    self.message = (str(error).replace("ERROR: ", "")[:300], ACCENT)
                self.progress = 0.0
            finally:
                self.is_busy = False

        def download_art(self, url, folder):
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            kind = self.extension.lower()
            failed = 0
            with self.new_temp(folder) as work:
                raw = Path(work)
                self.message = ("Getting the picture...", MUTED)
                if self.site == "Spotify":
                    name, picture = spotify_art(url)
                    (raw / (yt_dlp.utils.sanitize_filename(name) + ".jpg")).write_bytes(picture)
                else:
                    options = {
                        "skip_download": True,
                        "writethumbnail": True,
                        "paths": {"home": str(raw)},
                        "outtmpl": "%(title).120B.%(ext)s",
                        "noplaylist": not self.is_playlist,
                        "ignoreerrors": self.is_playlist,
                        "quiet": True,
                        "noprogress": True,
                        "no_color": True,
                    }
                    options.update(self.js_options())
                    if self.is_playlist:
                        options["outtmpl"] = "%(playlist_title|Playlist)s/%(title).120B.%(ext)s"
                    else:
                        options["playlist_items"] = "1"
                    failed = self.run_ytdlp(options, url)
                files = sorted(f for f in raw.rglob("*") if f.suffix.lower() in PICTURE_SUFFIXES)
                if not files:
                    raise ValueError("No picture was found for that link.")
                for file in files:
                    self.stop_if_cancelled()
                    place = folder / file.parent.relative_to(raw)
                    place.mkdir(parents=True, exist_ok=True)
                    made = file.with_name("converted" + kind)
                    convert_picture(ffmpeg, file, made)
                    target, copy = place / (file.stem + kind), 2
                    while target.exists():
                        target = place / f"{file.stem} ({copy}){kind}"
                        copy += 1
                    shutil.move(made, target)
                    self.saved_count += 1
            self.progress = 1.0
            if self.saved_count == 1:
                self.message = (f"Done! Your {self.extension} is saved.", "#4ade80")
            else:
                skipped = " Some were skipped." if failed else ""
                self.message = (f"Done! Saved {self.saved_count} {self.extension} files.{skipped}", "#4ade80")

        def media_options(self, ffmpeg):
            options = {
                "format": "bestaudio/best",
                "outtmpl": "%(title)s.%(ext)s",
                "noplaylist": True,
                "playlist_items": "1",
                "ffmpeg_location": ffmpeg,
                "postprocessors": [{"key": "FFmpegExtractAudio",
                                    "preferredcodec": AUDIO_TYPES.get(self.extension[1:], "mp3"),
                                    "preferredquality": "0" if self.extension == ".OGG" else "320"}],
                "progress_hooks": [self.on_progress],
                "postprocessor_hooks": [self.on_converted],
                "quiet": True,
                "noprogress": True,
                "no_color": True,
            }
            options.update(self.js_options())
            if self.site in ("Twitter", "TikTok"):
                options["outtmpl"] = "%(title).120B.%(ext)s"
            if self.site == "Twitter":
                del options["playlist_items"]
                options["noplaylist"] = False
            if self.wants_video:
                del options["postprocessors"]
                sound = "aac" if self.extension in (".MP4", ".MOV") else "opus"
                codec = "h264" if self.extension in (".MP4", ".MOV") else "vp9"
                options["format"] = "bv*+ba/b"
                options["format_sort"] = ["res", "fps", f"vcodec:{codec}", f"acodec:{sound}"]
                options["merge_output_format"] = "mkv"
            try:
                yt_dlp.postprocessor.ffmpeg.FFmpegPostProcessor._ffmpeg_location.set(ffmpeg)
            except AttributeError:
                pass
            if self.clipping:
                options["force_keyframes_at_cuts"] = True
                options["external_downloader_args"] = {
                    "ffmpeg_o": ["-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "320k"]}
                if self.clip_range:
                    options["download_ranges"] = yt_dlp.utils.download_range_func(None, [self.clip_range])
                if self.extension == ".GIF":
                    options["format_sort"] = ["res:720", "fps"]
            return options

        def match_spotify_song(self, url):
            self.message = ("Finding the song...", MUTED)
            name, artists, length = spotify_info(url)
            with yt_dlp.YoutubeDL({"quiet": True, "extract_flat": True}) as search:
                found = search.extract_info(f"ytsearch8:{artists} {name}", download=False)["entries"]
            results = [r for r in found if r]
            if not results:
                raise ValueError("Couldn't find that song on YouTube.")
            safe = yt_dlp.utils.sanitize_filename(name).replace("%", "%%")
            return pick_youtube_match(results, name, length), safe + ".%(ext)s"

        def fit_clip_to_video(self, url, options):
            try:
                with yt_dlp.YoutubeDL({"quiet": True, "noprogress": True, **self.js_options()}) as lister:
                    length = lister.extract_info(url, download=False, process=False).get("duration")
            except Exception:
                return
            if not length:
                return
            start, end = self.clip_range
            if start >= length:
                raise ValueError(f"That start time is past the end of the video, which is {clock_text(length)} long.")
            self.clip_range = (start, min(end, length))
            options["download_ranges"] = yt_dlp.utils.download_range_func(None, [self.clip_range])

        def download_media(self, url, folder):
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            options = self.media_options(ffmpeg)
            options["paths"] = {"home": str(folder)}
            if self.clipping and self.clip_range:
                self.message = ("Checking the video length...", MUTED)
                self.fit_clip_to_video(url, options)
            if self.site == "Spotify":
                url, options["outtmpl"] = self.match_spotify_song(url)
            if self.is_playlist and self.wants_video:
                self.download_video_playlist(url, folder, options, ffmpeg)
                return
            if self.is_playlist:
                options.pop("playlist_items", None)
                options["noplaylist"] = False
                options["ignoreerrors"] = True
                options["outtmpl"] = "%(playlist_title|Playlist)s/%(title)s.%(ext)s"
            if self.site in ("Twitter", "TikTok", "Spotify") or self.wants_video:
                with self.new_temp(folder) as work:
                    options["paths"] = {"home": work}
                    failed = self.run_ytdlp(options, url)
                    self.move_results(Path(work), folder, ffmpeg)
            else:
                failed = self.run_ytdlp(options, url)
            self.finish_message(failed)

        def download_video_playlist(self, url, folder, options, ffmpeg):
            listing = {"quiet": True, "extract_flat": True, "noprogress": True}
            listing.update(self.js_options())
            with yt_dlp.YoutubeDL(listing) as lister:
                info = lister.extract_info(url, download=False)
            entries = [e for e in (info.get("entries") or []) if e and e.get("url")]
            if not entries:
                raise ValueError("That playlist has no videos.")
            place = folder / yt_dlp.utils.sanitize_filename(info.get("title") or "Playlist")
            self.item_total = len(entries)
            skipped = 0
            for number, entry in enumerate(entries, 1):
                self.stop_if_cancelled()
                self.item_number = number
                try:
                    with self.new_temp(folder) as work:
                        single = dict(options, paths={"home": work}, outtmpl="%(title).120B.%(ext)s")
                        self.run_ytdlp(single, entry["url"])
                        self.move_results(Path(work), place, ffmpeg)
                except yt_dlp.utils.DownloadCancelled:
                    raise
                except Exception:
                    self.stop_if_cancelled()
                    write_log(traceback.format_exc())
                    skipped += 1
            self.finish_message(skipped)

        def move_results(self, work, destination, ffmpeg):
            if self.wants_video:
                files = sorted(f for f in work.rglob("*") if f.is_file() and f.suffix not in (".part", ".ytdl"))
            else:
                files = sorted(f for f in work.rglob("*" + self.extension.lower()) if f.is_file())
            if not files:
                raise ValueError("Nothing was downloaded. For clips, check that the times are inside the video.")
            for number, file in enumerate(files, 1):
                self.stop_if_cancelled()
                place = destination / file.parent.relative_to(work)
                place.mkdir(parents=True, exist_ok=True)
                if self.wants_video:
                    self.message = (f"Converting{self.counter_text} to {self.extension}...", MUTED)

                    def show_conversion(fraction, position=number - 1):
                        overall = (position + fraction) / len(files)
                        self.progress = (self.item_number - 1 + 0.5 + 0.5 * overall) / self.item_total

                    made = file.with_name(f"converted-{number}{self.extension.lower()}")
                    convert_file(ffmpeg, file, made, show_conversion)
                    if self.clipping:
                        self.clip_seconds = read_duration(run_ffmpeg([ffmpeg, "-hide_banner", "-i", str(made)])[1])
                else:
                    made = file
                end = "" if made.suffix == ".png" else made.suffix
                target, copy = place / (file.stem + end), 2
                while target.exists():
                    target = place / f"{file.stem} ({copy}){end}"
                    copy += 1
                shutil.move(made, target)
                self.saved_count += 1

        def finish_message(self, failed):
            self.progress = 1.0
            if self.clipping and self.clip_seconds:
                self.message = (f"Done! Your {self.extension} clip is saved ({self.clip_seconds:.1f} seconds).", "#4ade80")
            elif not self.is_playlist:
                self.message = (f"Done! Your {self.extension} is saved.", "#4ade80")
            elif self.saved_count:
                skipped = " Some videos were skipped." if failed else ""
                self.message = (f"Done! Saved {self.saved_count} {self.extension} files.{skipped}", "#4ade80")
            else:
                self.message = ("Couldn't download that playlist.", ACCENT)

    app = App(root)
    app.pack(fill="both", expand=True)

    def close_window():
        app.cancel_flag.set()
        stop_ffmpeg()
        if app.worker is not None and app.worker.is_alive():
            app.worker.join(timeout=5)
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", close_window)


if __name__ == "__main__":
    add_font()
    main()


# Hi, sorry my codes a mess
