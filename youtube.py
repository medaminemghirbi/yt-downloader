from pytubefix import YouTube, Playlist
from pytubefix.cli import on_progress
import os
from urllib.parse import urlparse, parse_qs

INPUT_FILE = "urls.txt"
OUTPUT_FOLDER = "./downloads/tarab"


def safe_rename(filepath):
    base, ext = os.path.splitext(filepath)
    counter = 1
    new_filepath = filepath

    while os.path.exists(new_filepath):
        new_filepath = f"{base}({counter}){ext}"
        counter += 1

    return new_filepath


def extract_watch_video_url(url):
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    video_id = query.get("v", [None])[0]

    if video_id:
        return f"https://www.youtube.com/watch?v={video_id}"

    return url


def is_real_playlist_url(url):
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    playlist_id = query.get("list", [None])[0]

    if not playlist_id:
        return False

    # list=RD... is YouTube Mix/Radio and often does not expose playlist items via pytubefix.
    if playlist_id.startswith("RD"):
        return False

    return True


def entry_key(url):
    """What an entry downloads: a whole playlist, or one video."""
    if is_real_playlist_url(url):
        return "list:" + parse_qs(urlparse(url).query)["list"][0]
    return extract_watch_video_url(url)


def is_link(text):
    parsed = urlparse(text)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def audio_stream(url, on_progress_callback=None):
    """The audio-only stream of one video (a pytubefix Stream)."""
    stream = YouTube(url, on_progress_callback=on_progress_callback).streams.filter(only_audio=True).first()
    if stream is None:
        raise ValueError("This video has no audio stream.")
    return stream


def mp3_name(path):
    """Same name with .mp3: the audio is saved as-is, only the extension changes."""
    return os.path.splitext(path)[0] + ".mp3"


def download_video(url, output_folder, on_progress_callback=on_progress, log=print):
    ys = audio_stream(url, on_progress_callback)

    out_file = ys.download(output_path=output_folder)

    new_file = safe_rename(mp3_name(out_file))
    os.rename(out_file, new_file)

    log(f"Done → {new_file}")


def download_playlist(url, output_folder, on_progress_callback=on_progress, log=print):
    pl = Playlist(url)
    video_urls = pl.video_urls

    if not video_urls:
        log("Playlist is empty or inaccessible. Falling back to single video download.")
        download_video(extract_watch_video_url(url), output_folder, on_progress_callback, log)
        return

    log(f"Playlist detected → {len(video_urls)} videos found.")

    for index, video_url in enumerate(video_urls, start=1):
        try:
            log(f"({index}/{len(video_urls)}) Downloading: {video_url}")
            download_video(video_url, output_folder, on_progress_callback, log)
        except Exception as e:
            log(f"❌ Error downloading {video_url}: {e}")


def download_all(urls, output_folder, on_progress_callback=on_progress, log=print):
    os.makedirs(output_folder, exist_ok=True)

    # Several lines can point at the same video or the same album (e.g. &index=2, &index=3):
    # download each target once instead of creating "Song(1).mp3", "Song(2).mp3", ...
    unique = {}
    for url in urls:
        unique.setdefault(entry_key(url), url)
    if len(unique) < len(urls):
        log(f"Skipped {len(urls) - len(unique)} duplicate entries.")

    for url in unique.values():
        try:
            if is_real_playlist_url(url):
                download_playlist(url, output_folder, on_progress_callback, log)
            else:
                url = extract_watch_video_url(url)
                log(f"Downloading: {url}")
                download_video(url, output_folder, on_progress_callback, log)
        except Exception as e:
            log(f"❌ Error: {url}: {e}")

    log("All downloads completed! 🎉")


if __name__ == "__main__":
    with open(INPUT_FILE, "r") as f:
        urls = [line.strip() for line in f if line.strip()]
    print(f"Found {len(urls)} entries.\n")
    download_all(urls, OUTPUT_FOLDER)
