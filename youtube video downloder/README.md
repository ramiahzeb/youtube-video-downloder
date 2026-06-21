# TubeSave - YouTube Downloader Interface

A responsive Flask web app that uses `yt-dlp` on the backend to inspect a YouTube video URL and download available video, audio, and video-only formats.

## Features

- Works on desktop and mobile screens.
- Input box for YouTube links, including regular videos, Shorts, embeds, and `youtu.be` URLs.
- Shows video title, thumbnail, duration, and available formats.
- Clearly labels 144p, 240p, 360p, 480p, 720p, 1080p, audio only, Video + Audio, and Video only formats when available.
- Downloads normal merged formats, such as many 360p streams, directly.
- Detects video-only streams, such as many 720p and 1080p YouTube formats, then downloads the best audio stream and merges both streams with FFmpeg.
- Prefers MP4/H264 video with M4A/AAC audio where YouTube provides those formats.
- Marks 720p and 1080p MP4/H264 options as recommended.
- Handles invalid links, private videos, unavailable videos, blocked videos, missing FFmpeg, and videos with no formats.
- Uses portable FFmpeg from `tools/ffmpeg/bin/ffmpeg.exe` and does not depend on the global Windows PATH.
- Includes a visible permission disclaimer.

## Folder Structure

```text
youtube video downloder/
|-- app.py
|-- requirements.txt
|-- README.md
|-- static/
|   |-- css/
|   |   `-- styles.css
|   `-- js/
|       `-- app.js
|-- tools/
|   `-- ffmpeg/
|       `-- bin/
|           `-- ffmpeg.exe
`-- templates/
    `-- index.html
```

## Installation

1. Create and activate a virtual environment:

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

macOS or Linux:

```bash
source .venv/bin/activate
```

2. Install Python dependencies:

```bash
pip install -r requirements.txt
```

3. Set up portable FFmpeg for merged 720p, 1080p, and higher downloads:

Create this folder:

```text
tools/ffmpeg/bin
```

Put `ffmpeg.exe` inside it:

```text
tools/ffmpeg/bin/ffmpeg.exe
```

Restart the Flask app after adding `ffmpeg.exe`, then test a 1080p download with audio.

The app uses this project-local FFmpeg folder directly:

```python
ffmpeg_location = "tools/ffmpeg/bin"
```

It does not require FFmpeg to be installed globally or added to the Windows PATH.

## Run the App

```bash
python app.py
```

Then open:

```text
http://127.0.0.1:5000
```

## How It Works

1. The browser sends the pasted YouTube URL to `/api/info`.
2. Flask validates the URL and asks `yt-dlp` for video metadata without downloading the video.
3. The frontend groups formats by Video + Audio, Video only, and Audio only.
4. When a download button is clicked, the frontend calls `/api/download`.
5. If the selected format already has video and audio, Flask downloads that format normally.
6. If the selected format is video-only, Flask uses a `format_id+bestaudio` selector, downloads both streams, and asks portable FFmpeg from `tools/ffmpeg/bin` to merge them into one MP4 file.

## Important Disclaimer

Only download videos you own or have permission to use. Respect YouTube's Terms of Service, copyright law, and the rights of video creators.
