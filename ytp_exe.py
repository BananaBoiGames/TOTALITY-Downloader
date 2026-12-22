import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
import webbrowser
import tkinter as tk
from tkinter import messagebox
from pathlib import Path
from urllib.parse import urlparse

BG, CARD, ACCENT, MUTED, LINE = "#0f0f12", "#1c1c22", "#FE0032", "#8b8b96", "#a5a5b0"
BAR_RED = "#F72A56"
TOGGLE_RED = "#F72A56"
REPO_URL = "https://github.com/BananaBoiGames/TOTALITY-Downloader"
HOVER_GRAY = "#2a2a33"
HIDE_CONSOLE = 0x08000000

WIDTH, HEIGHT = 480, 580
SITES = {"YouTube": ("youtube.com", "youtu.be"), "Twitter": ("twitter.com", "x.com"),
         "TikTok": ("tiktok.com",), "SoundCloud": ("soundcloud.com",), "Spotify": ("open.spotify.com",)}
SPOTIFY_LABEL = "Spotify\n(EXPERIMENTAL)"
SITE_COLORS = {"YouTube": "#FE0032", "Twitter": "#4A4A52", "TikTok": "#25F4EE",
               "SoundCloud": "#FE4000", "Spotify": "#1ED760"}
AUDIO_TYPES = {"MP3": "mp3", "OGG": "vorbis", "WAV": "wav", "FLAC": "flac"}
VIDEO_TYPES = {"YouTube": ["MP4", "WEBM", "MOV", "MKV"], "Twitter": ["MP4", "MKV", "MOV"],
               "TikTok": ["MP4", "MKV", "MOV"]}
CLIP_TYPES = ["MP4", "GIF"]
GIF_TYPES = ["GIF", "Single frames", "WEBP"]
FONT = "YT2MP3 Condensed"


def find_file(filename):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / filename


FONT_PATH = find_file("Adult-Swim-Font.ttf")


def add_font():
    if not FONT_PATH.exists():
        return
    try:
        if os.name == "nt":
            import ctypes
            ctypes.windll.gdi32.AddFontResourceExW(str(FONT_PATH), 0x10, 0)
        else:
            where = "Library/Fonts" if sys.platform == "darwin" else ".local/share/fonts"
            target = Path.home() / where / FONT_PATH.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(FONT_PATH, target)
    except OSError:
        pass


def deno_location():
    app_data = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    return app_data / "TOTALITY" / "runtime" / "deno.exe"


def deno_runs(path):
    try:
        result = subprocess.run([str(path), "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=15, creationflags=HIDE_CONSOLE if os.name == "nt" else 0)
        return result.returncode == 0
    except Exception:
        return False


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
        request = urllib.request.Request(url, headers={"User-Agent": "TOTALITY"})
        with urllib.request.urlopen(request, timeout=30) as response, open(archive, "wb") as output:
            total = int(response.headers.get("Content-Length", 0))
            received = 0
            while True:
                chunk = response.read(1024 * 256)
                if not chunk:
                    break
                output.write(chunk)
                received += len(chunk)
                if total:
                    report_progress(min(received / total, 1.0))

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
            status["path"] = get_deno(update_progress)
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
        if status["error"]:
            message = ("TOTALITY couldn't download its required YouTube component. "
                       "Check your internet connection and try again.")
            messagebox.showerror("Setup failed", message + "\n\n" + status["error"], parent=root)
            root.destroy()
            return
        setup.destroy()
        run_app(root, status["path"])

    poll()
    root.mainloop()


def spotify_info(url):
    track = re.search(r"/track/([A-Za-z0-9]+)", url)
    if not track:
        raise ValueError("Paste a link to a single Spotify song.")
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


def convert_file(ffmpeg, source, target):
    flags = {"creationflags": HIDE_CONSOLE} if os.name == "nt" else {}
    info = subprocess.run([ffmpeg, "-hide_banner", "-i", str(source)], capture_output=True,
                          text=True, errors="replace", **flags).stderr
    video = re.search(r"Video: (\w+)", info)
    audio = re.search(r"Audio: (\w+)", info)
    video, audio = video and video[1], audio and audio[1]
    kind = target.suffix[1:].upper()

    if kind == "PNG":
        target.mkdir()
        target, args = target / "frame_%05d.png", ["-fps_mode", "passthrough", "-an"]
    elif kind == "GIF":
        args = ["-vf", "split[a][b];[a]palettegen[p];[b][p]paletteuse", "-loop", "0", "-an"]
    elif kind == "WEBP":
        args = ["-c:v", "libwebp_anim", "-lossless", "1", "-loop", "0", "-an"]
    elif kind == "MKV":
        args = ["-c", "copy"]
    elif kind == "WEBM":
        args = ["-c:v", "copy"] if video in ("vp8", "vp9", "av1") else [
            "-c:v", "libvpx-vp9", "-crf", "24", "-b:v", "0", "-row-mt", "1"]
        args += ["-c:a", "copy"] if audio in ("opus", "vorbis") else ["-c:a", "libopus", "-b:a", "192k"]
    else:
        can_copy = ("h264", "hevc", "av1") if kind == "MP4" else ("h264", "hevc")
        args = ["-c:v", "copy"] if video in can_copy else [
            "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p"]
        args += ["-c:a", "copy"] if audio == "aac" else ["-c:a", "aac", "-b:a", "256k"]

    result = subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(source), *args, str(target)],
                          capture_output=True, text=True, errors="replace", **flags)
    if result.returncode != 0:
        raise RuntimeError("Converting failed: " + result.stderr.strip()[-120:])


def to_seconds(text):
    total = 0.0
    for part in text.strip().split(":"):
        total = total * 60 + float(part)
    return total


def run_app(root, deno_file):
    import customtkinter as ctk
    import imageio_ffmpeg
    import yt_dlp
    from tkinter import filedialog
    from PIL import Image, ImageSequence

    def load_gif(name):
        path = find_file(name)
        if not path.exists():
            return []
        frames = []
        with Image.open(path) as gif:
            for frame in ImageSequence.Iterator(gif):
                delay = frame.info.get("duration") or 40
                picture = frame.convert("RGBA").crop((74, 82, 167, 175))
                frames.append((ctk.CTkImage(dark_image=picture, light_image=picture, size=(80, 80)), delay))
        return frames

    ctk.deactivate_automatic_dpi_awareness()
    ctk.set_appearance_mode("dark")

    class App(ctk.CTkFrame):
        def __init__(self, root):
            super().__init__(root, fg_color=BG, corner_radius=0)
            downloads = Path.home() / "Downloads"
            self.folder = downloads if downloads.is_dir() else Path.home()
            self.message = ("", MUTED)
            self.progress = 0.0
            self.is_busy = False
            self.last_drawn = {}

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
            ctk.CTkButton(row, text="Choose folder", fg_color=CARD, hover_color=HOVER_GRAY,
                          command=self.choose_folder, **style).pack(side="left", padx=(0, 12))
            self.download_button = ctk.CTkButton(row, text="Download", fg_color=ACCENT, hover_color=ACCENT,
                                        command=self.start_download, **style)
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
            self.clipping, self.clip_range = False, None

            self.path_label = ctk.CTkLabel(self, text="", text_color=MUTED, font=(FONT, 14))
            self.path_label.pack()
            self.progress_bar = ctk.CTkProgressBar(self, width=400, height=10, corner_radius=0, border_width=1,
                                          border_color=LINE, fg_color=CARD, progress_color=BAR_RED)
            self.progress_bar.pack(pady=10)
            self.status_label = ctk.CTkLabel(self, text="", wraplength=420, font=(FONT, 15))
            self.status_label.pack()
            self.idle, self.working = load_gif("piz1.gif"), load_gif("piz2.gif")
            self.sprite = ctk.CTkLabel(self, text="", width=80, height=80, cursor="hand2")
            self.sprite.bind("<Button-1>", self.open_repo)
            x, y, corner = random.choice(
                [(0, 0, "nw"), (1, 0, "ne"), (0, 1, "sw"), (1, 1, "se")])
            self.sprite.place(relx=x, rely=y, anchor=corner)
            self.frame_number, self.current_frames = 0, None
            self.play_sprite()
            self.keep_updating()

        def pick_list_tab(self, value):
            self.is_playlist = value.startswith("Playlist")
            self.link_box.delete(0, "end")
            self.link_box.configure(placeholder_text=self.link_hint())
            self.message, self.progress = ("", MUTED), 0.0
            self.focus()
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
            ending = "CLIP" if self.mode_tabs.get() == "Clips" else self.extension
            self.title_label.configure(text=f"{self.site} -> {ending}")

        def pick_site(self, value):
            self.site = "Spotify" if value == SPOTIFY_LABEL else value
            single = "Single audio" if self.site in ("SoundCloud", "Spotify") else "Single video"
            self.list_tabs.configure(values=[single, "Playlist (EXPERIMENTAL)"])
            self.list_tabs.set(single)
            self.pick_list_tab(single)
            third = "Clips" if self.site in ("YouTube", "TikTok") else "GIF"
            kind = self.mode_tabs.get()
            if self.site not in VIDEO_TYPES:
                kind = "Audio"
            elif kind in ("Clips", "GIF"):
                kind = third
            self.mode_tabs.configure(values=["Audio", "Video", third])
            self.mode_tabs.set(kind)
            self.pick_mode(self.mode_tabs.get())
            self.recolor()

        def pick_mode(self, value):
            self.wants_video = value != "Audio"
            choices = {"Audio": list(AUDIO_TYPES), "Video": VIDEO_TYPES.get(self.site),
                       "GIF": GIF_TYPES, "Clips": CLIP_TYPES}[value]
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
            toggle_color, toggle_text = (TOGGLE_RED, "white") if self.site == "TikTok" else (color, text)
            groups = ((self.site_tabs, color, text), (self.list_tabs, toggle_color, toggle_text),
                      (self.mode_tabs, toggle_color, toggle_text))
            for tabs, tab_color, tab_text in groups:
                tabs.configure(selected_color=tab_color, selected_hover_color=tab_color)
                for button in tabs._buttons_dict.values():
                    chosen = button.cget("text") == tabs.get()
                    button.configure(text_color=tab_text if chosen else "white",
                                     text_color_disabled=tab_text if chosen else "#8b8b96")
            self.download_button.configure(fg_color=color, hover_color=color, text_color=text)
            self.progress_bar.configure(progress_color=BAR_RED if self.site == "YouTube" else color)
            self.type_menu.configure(dropdown_hover_color=color)

        def pick_type(self, value):
            self.extension = ".PNG" if value == "Single frames" else "." + value
            self.message, self.progress = ("", MUTED), 0.0
            self.update_title()

        def open_repo(self, event=None):
            webbrowser.open(REPO_URL)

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
            self.set_if_changed(self.download_button, state=state)
            no_playlists = self.site in ("Twitter", "TikTok", "Spotify") or self.mode_tabs.get() == "Clips"
            self.set_if_changed(self.list_tabs, state="disabled" if self.is_busy or no_playlists else "normal")
            self.set_if_changed(self.site_tabs, state=state)
            self.set_if_changed(self.type_menu, state=state)
            sites = {"Audio": SITES, "Video": VIDEO_TYPES, "GIF": ("Twitter",), "Clips": ("YouTube", "TikTok")}
            for kind, button in self.mode_tabs._buttons_dict.items():
                allowed = not self.is_busy and self.site in sites[kind] and self.site in VIDEO_TYPES
                self.set_if_changed(button, state="normal" if allowed else "disabled")
            self.after(100, self.keep_updating)

        def start_download(self):
            url = self.link_box.get().strip()
            if self.is_busy:
                return
            host = urlparse(url if "://" in url else "https://" + url).hostname or ""
            domains = SITES[self.site]
            if not any(host == d or host.endswith("." + d) for d in domains):
                self.message = (f"Please paste a {self.site} link.", ACCENT)
                return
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
            self.saved_count, self.counter_text = 0, ""
            self.is_busy, self.progress = True, 0.0
            self.message = ("Starting...", MUTED)
            threading.Thread(target=self.run_download, args=(url, self.folder), daemon=True).start()

        def on_progress(self, data):
            info = data.get("info_dict", {})
            index, count = info.get("playlist_autonumber"), info.get("n_entries")
            if not (self.is_playlist and index and count):
                index, count = 1, 1
            self.counter_text = f" {index} of {count}" if self.is_playlist else ""
            if data["status"] == "downloading":
                total = data.get("total_bytes") or data.get("total_bytes_estimate")
                part = min(data["downloaded_bytes"] / total, 1.0) if total else 0
                self.progress = (index - 1 + part) / count
                self.message = (f"Downloading{self.counter_text}...", MUTED)
            elif data["status"] == "finished":
                self.progress = index / count
                self.message = (f"Converting{self.counter_text} to {self.extension}...", MUTED)

        def on_converted(self, data):
            if data["status"] == "finished" and data["postprocessor"] == "ExtractAudio":
                self.saved_count += 1

        def run_download(self, url, folder):
            options = {
                "format": "bestaudio/best",
                "paths": {"home": str(folder)},
                "outtmpl": "%(title)s.%(ext)s",
                "noplaylist": True,
                "playlist_items": "1",
                "ffmpeg_location": imageio_ffmpeg.get_ffmpeg_exe(),
                "js_runtimes": {"deno": {"path": str(deno_file)}},
                "remote_components": ["ejs:github"],
                "postprocessors": [{"key": "FFmpegExtractAudio",
                                    "preferredcodec": AUDIO_TYPES.get(self.extension[1:], "mp3"),
                                    "preferredquality": "0" if self.extension == ".OGG" else "320"}],
                "progress_hooks": [self.on_progress],
                "postprocessor_hooks": [self.on_converted],
                "quiet": True,
                "noprogress": True,
                "no_color": True,
            }
            temp_folder = None
            if self.site in ("Twitter", "TikTok"):
                options["outtmpl"] = "%(title).120B.%(ext)s"
                temp_folder = tempfile.TemporaryDirectory(dir=folder, ignore_cleanup_errors=True)
                options["paths"] = {"home": temp_folder.name}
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
            yt_dlp.postprocessor.ffmpeg.FFmpegPostProcessor._ffmpeg_location.set(options["ffmpeg_location"])
            if self.clipping:
                options["force_keyframes_at_cuts"] = True
                options["external_downloader_args"] = {
                    "ffmpeg_o": ["-c:v", "libx264", "-crf", "17", "-c:a", "aac", "-b:a", "320k"]}
                if self.clip_range:
                    options["download_ranges"] = yt_dlp.utils.download_range_func(None, [self.clip_range])
                if self.extension == ".GIF":
                    options["format_sort"] = ["res:720", "fps"]
            if self.site == "Spotify" or (self.wants_video and temp_folder is None):
                temp_folder = tempfile.TemporaryDirectory(dir=folder, ignore_cleanup_errors=True)
                options["paths"] = {"home": temp_folder.name}
            if self.is_playlist:
                del options["playlist_items"]
                options["noplaylist"] = False
                options["ignoreerrors"] = True
                options["outtmpl"] = "%(playlist_title|Playlist)s/%(title)s.%(ext)s"
            try:
                if self.site == "Spotify":
                    self.message = ("Finding the song...", MUTED)
                    name, artists, length = spotify_info(url)
                    with yt_dlp.YoutubeDL({"quiet": True, "extract_flat": True}) as search:
                        results = search.extract_info(f"ytsearch5:{artists} {name}", download=False)["entries"]
                    if not results:
                        raise ValueError("Couldn't find that song on YouTube.")
                    def gap(result):
                        return abs((result.get("duration") or 0) - length)

                    url = next((r for r in results if gap(r) <= 5), min(results, key=gap))["url"]
                    safe = yt_dlp.utils.sanitize_filename(name).replace("%", "%%")
                    options["outtmpl"] = safe + ".%(ext)s"
                with yt_dlp.YoutubeDL(options) as ydl:
                    failed = ydl.download([url])
                if temp_folder:
                    pattern = "*" if self.wants_video else "*" + self.extension.lower()
                    files = sorted(f for f in Path(temp_folder.name).rglob(pattern) if f.is_file())
                    self.saved_count = 0
                    for number, file in enumerate(files, 1):
                        place = folder / file.parent.relative_to(temp_folder.name)
                        place.mkdir(parents=True, exist_ok=True)
                        if self.wants_video:
                            self.message = (f"Converting to {self.extension}, this can take a while...", MUTED)
                            made = file.with_name(f"converted-{number}{self.extension.lower()}")
                            convert_file(options["ffmpeg_location"], file, made)
                        else:
                            made = file
                        end = "" if made.suffix == ".png" else made.suffix
                        target, copy = place / (file.stem + end), 2
                        while target.exists():
                            target = place / f"{file.stem} ({copy}){end}"
                            copy += 1
                        shutil.move(made, target)
                        self.saved_count += 1
                if not self.is_playlist:
                    self.message = (f"Done! Your {self.extension} is saved.", "#4ade80")
                elif self.saved_count:
                    skipped = " Some videos were skipped." if failed else ""
                    self.message = (f"Done! Saved {self.saved_count} {self.extension} files.{skipped}", "#4ade80")
                else:
                    self.message = ("Couldn't download that playlist.", ACCENT)
            except Exception as error:
                self.message = (str(error).replace("ERROR: ", "")[:160], ACCENT)
                self.progress = 0.0
            finally:
                if temp_folder:
                    temp_folder.cleanup()
                self.is_busy = False

    App(root).pack(fill="both", expand=True)


if __name__ == "__main__":
    add_font()
    main()


# Hi, sorry my codes a mess
