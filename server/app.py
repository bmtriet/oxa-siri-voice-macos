#!/usr/bin/env python3
"""Local HTTP API + test UI for macOS Siri voices (Siri Voice 1-4).

Run:  python3 server/app.py [--port 8790] [--host 127.0.0.1]

Endpoints
---------
GET  /                 test UI
GET  /health           {"ok": true, ...}
GET  /voices           downloaded Siri voices (+ "Siri Voice N" labels)
POST /api/tts          body JSON {"text": ...} -> audio/mpeg (mp3)
POST /api/tts/url      same, but returns {"url": "/audio/<id>.mp3", ...}
POST /api/speak        generate + play through the speakers
POST /api/stop         stop the current playback
GET  /audio/<name>     serve generated files (supports Range)
"""

from __future__ import annotations

import argparse
import json
import os
import plistlib
import re
import shutil
import subprocess
import threading
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

try:
    from docs import DOCS_HTML, LLMS_TXT, OPENAPI
    from guide import GUIDE_HTML
except ImportError:  # imported as a package (python -m server.app)
    from .docs import DOCS_HTML, LLMS_TXT, OPENAPI
    from .guide import GUIDE_HTML

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BIN = ROOT / "bin" / "siritts"
AUDIO_DIR = Path(os.environ.get("TTS_AUDIO_DIR", ROOT / ".audio"))
IMG_DIR = ROOT / "docs" / "img"
MAX_TEXT = 5000
MAX_FILES = 200

_speak_lock = threading.Lock()
_tts_lock = threading.Lock()
_current_player: subprocess.Popen | None = None


class TTSError(RuntimeError):
    pass


def probe_duration(path: Path) -> float | None:
    """Seconds of the final file (after speed post-processing), via ffprobe."""
    tool = shutil.which("ffprobe")
    if not tool:
        return None
    proc = subprocess.run(
        [tool, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True,
    )
    try:
        value = float(proc.stdout.strip())
    except ValueError:
        return None
    return value if value > 0 else None


def synthesize(text: str, voice: str = "", lang: str = "", speed: float = 1.0,
               pitch: float = 1.0, volume: float = 1.0) -> dict:
    """Run bin/siritts and return {'file', 'duration', 'voice', 'language', ...}."""
    text = (text or "").strip()
    if not text:
        raise TTSError("text is required")
    if len(text) > MAX_TEXT:
        raise TTSError(f"text is too long (max {MAX_TEXT} characters)")

    binary = Path(os.environ.get("TTS_BIN", DEFAULT_BIN))
    if not binary.exists():
        raise TTSError(f"missing {binary} — build it with `make`")

    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    audio_id = uuid.uuid4().hex
    out_path = AUDIO_DIR / f"{audio_id}.mp3"

    args = [str(binary), "--text", text, "--format", "mp3", "--json", "--out", str(out_path)]
    if voice:
        args += ["--voice", voice]
    if lang:
        args += ["--lang", lang]
    if speed != 1.0:
        args += ["--speed", f"{speed:g}"]
    if pitch != 1.0:
        args += ["--pitch", str(pitch)]
    if volume != 1.0:
        args += ["--volume", str(volume)]

    with _tts_lock:  # the daemon is happier with one request at a time
        proc = subprocess.run(args, capture_output=True, text=True, timeout=180)

    if proc.returncode != 0:
        message = (proc.stderr or proc.stdout or "").strip() or f"siritts exited {proc.returncode}"
        raise TTSError(message)

    try:
        info = json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise TTSError(f"unexpected siritts output: {proc.stdout[:500]!r}")

    info["file"] = str(out_path)
    info["id"] = audio_id
    info["url"] = f"/audio/{audio_id}.mp3"
    info["speed"] = speed
    duration = probe_duration(out_path)
    if duration is not None:
        info["duration"] = duration
    prune_audio()
    return info


def prune_audio() -> None:
    try:
        files = sorted(AUDIO_DIR.glob("*.mp3"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[MAX_FILES:]:
            old.unlink(missing_ok=True)
    except OSError:
        pass


def play(path: str) -> None:
    global _current_player
    with _speak_lock:
        stop_playback()
        player = subprocess.Popen(
            ["/usr/bin/afplay", path],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        _current_player = player


def stop_playback() -> bool:
    global _current_player
    proc, _current_player = _current_player, None
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
        return True
    return False


VOICE_MAP = Path("/System/Library/PrivateFrameworks/SiriTTSService.framework"
                 "/Versions/A/Resources/AssistantVoiceMap.plist")

LANGUAGES = {"vi": "Tiếng Việt", "en": "English", "fr": "Français", "de": "Deutsch",
             "es": "Español", "it": "Italiano", "ja": "日本語", "ko": "한국어",
             "zh": "中文", "th": "ไทย", "id": "Indonesia", "pt": "Português"}
REGIONS = {"vnct": "Cần Thơ", "VN": "", "US": "US", "GB": "UK", "AU": "Úc", "CA": "Canada"}


def language_label(lang: str) -> str:
    if "-u-sd-" in lang:
        base, region = lang.split("-u-sd-", 1)
        name = LANGUAGES.get(base.split("-")[0], base)
        label = REGIONS.get(region, region)
        return f"{name} ({label})" if label else name
    parts = lang.split("-")
    name = LANGUAGES.get(parts[0], lang)
    if len(parts) > 1:
        label = REGIONS.get(parts[1], parts[1])
        if label:
            name += f" ({label})"
    return name


def siri_voice_labels() -> dict:
    """Map a concrete voice name (vi-VN-B) to its Settings label (Siri Voice 2)."""
    try:
        with VOICE_MAP.open("rb") as fh:
            mapping = plistlib.load(fh)
    except (OSError, plistlib.InvalidFileException):
        return {}
    labels = {}
    for entries in mapping.values():
        for entry in entries or []:
            name = entry.get("name")
            order = entry.get("order")
            if name and order and name not in labels:
                labels[name] = f"Siri Voice {int(order)}"
    return labels


def list_voices() -> dict:
    binary = Path(os.environ.get("TTS_BIN", DEFAULT_BIN))
    if not binary.exists():
        raise TTSError(f"missing {binary} — build it with `make`")
    proc = subprocess.run([str(binary), "--list-voices", "--json"],
                          capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise TTSError((proc.stderr or proc.stdout or "").strip())
    payload = json.loads(proc.stdout)
    labels = siri_voice_labels()
    default = payload.get("default") or {}

    voices = []
    for voice in payload.get("voices", []):
        match = re.search(r"gender: (\w+)", voice.get("description", ""))
        voice["gender"] = match.group(1) if match else ""
        voice["siriVoice"] = labels.get(voice.get("name", ""), "")
        voice["languageLabel"] = language_label(voice.get("language", ""))
        voice["default"] = voice.get("name") == default.get("name")
        voices.append(voice)

    # Siri voices first (by number), then the rest alphabetically.
    def sort_key(voice):
        number = re.sub(r"\D", "", voice["siriVoice"] or "")
        return (not voice["siriVoice"], int(number) if number else 99, voice["name"])

    voices.sort(key=sort_key)
    if default.get("language"):
        default["languageLabel"] = language_label(default["language"])
    return {"default": default, "voices": voices}


def _safe_voices() -> dict:
    try:
        return list_voices()
    except Exception:
        return {}


class Handler(BaseHTTPRequestHandler):
    server_version = "siritts-api/1.2"
    protocol_version = "HTTP/1.1"

    # ---------- helpers ----------
    def _json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _error(self, message: str, status: int = 400) -> None:
        self._json({"ok": False, "error": message}, status)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw)
        except ValueError:
            raise TTSError("body must be JSON")

    def _params(self) -> dict:
        params = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        if self.command == "POST":
            body = self._read_json()
            if isinstance(body, dict):
                params.update({k: v for k, v in body.items() if v is not None})
        return params

    def log_message(self, fmt: str, *args) -> None:  # quieter logs
        print(f"{self.address_string()} - {fmt % args}")

    # ---------- routes ----------
    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            body = INDEX_HTML.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if path in ("/docs", "/docs/"):
            body = DOCS_HTML.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if path in ("/guide", "/guide/"):
            body = GUIDE_HTML.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if path.startswith("/guide/img/"):
            self._serve_image(path[len("/guide/img/"):])
            return
        if path == "/openapi.json":
            self._json(OPENAPI)
            return
        if path == "/llms.txt":
            body = LLMS_TXT.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/health":
            voices = _safe_voices()
            self._json({"ok": True, "binary": str(Path(os.environ.get("TTS_BIN", DEFAULT_BIN))),
                        "voices": len(voices.get("voices", [])),
                        "defaultVoice": voices.get("default", {})})
            return
        if path == "/voices":
            try:
                self._json({"ok": True, **list_voices()})
            except TTSError as exc:
                self._error(str(exc), 500)
            return
        if path.startswith("/audio/"):
            self._serve_audio(path[len("/audio/"):])
            return
        self._error("not found", 404)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            params = self._params()
        except TTSError as exc:
            self._error(str(exc), 400)
            return

        if path in ("/api/tts", "/api/tts/url", "/api/speak"):
            text = str(params.get("text", ""))
            voice = str(params.get("voice", "") or "")
            lang = str(params.get("lang", "") or "")
            try:
                raw_speed = params.get("speed", params.get("rate", 1.0))
                speed = float(raw_speed if raw_speed not in (None, "") else 1.0)
                pitch = float(params.get("pitch", 1.0) or 1.0)
                volume = float(params.get("volume", 1.0) or 1.0)
            except (TypeError, ValueError):
                self._error("speed/pitch/volume must be numbers", 422)
                return
            if not (0.25 <= speed <= 4.0):
                self._error("speed must be between 0.25 and 4.0", 422)
                return
            try:
                info = synthesize(text, voice, lang, speed, pitch, volume)
            except TTSError as exc:
                self._error(str(exc), 422)
                return
            except subprocess.TimeoutExpired:
                self._error("synthesis timed out", 504)
                return

            if path == "/api/tts":
                self._send_audio_file(Path(info["file"]), params.get("download"), info)
            elif path == "/api/tts/url":
                self._json({"ok": True, **info})
            else:
                play(info["file"])
                self._json({"ok": True, **info, "playing": True})
            return

        if path == "/api/stop":
            self._json({"ok": True, "stopped": stop_playback()})
            return

        self._error("not found", 404)

    # ---------- audio ----------
    def _send_audio_file(self, path: Path, download: str | None = None,
                         info: dict | None = None) -> None:
        if not path.exists():
            self._error("audio not found", 404)
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Expose-Headers", "X-Voice, X-Duration, X-Audio-Id, X-Chars, X-Speed")
        if info:
            self.send_header("X-Voice", str(info.get("voice", "")))
            self.send_header("X-Duration", f"{float(info.get('duration', 0)):.3f}")
            self.send_header("X-Audio-Id", str(info.get("id", "")))
            self.send_header("X-Chars", str(info.get("chars", "")))
            self.send_header("X-Speed", f"{float(info.get('speed', 1.0)):g}")
        if download:
            safe = re.sub(r"[^A-Za-z0-9._-]+", "_", download)
            self.send_header("Content-Disposition", f'attachment; filename="{safe}"')
        self.end_headers()
        self.wfile.write(data)

    def _serve_image(self, name: str) -> None:
        name = os.path.basename(name)
        path = IMG_DIR / name
        if not name.lower().endswith(".png") or not path.is_file():
            self._error("image not found", 404)
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=3600")
        self.end_headers()
        self.wfile.write(data)

    def _serve_audio(self, name: str) -> None:
        name = os.path.basename(name)
        path = AUDIO_DIR / name
        if not path.exists() or path.suffix != ".mp3":
            self._error("audio not found", 404)
            return

        size = path.stat().st_size
        start, end = 0, size - 1
        range_header = self.headers.get("Range")
        if range_header and range_header.startswith("bytes="):
            try:
                spec = range_header[6:].split(",")[0]
                first, _, last = spec.partition("-")
                start = int(first) if first else 0
                if last:
                    end = min(int(last), size - 1)
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
            except ValueError:
                start, end = 0, size - 1

        length = end - start + 1
        self.send_response(206 if range_header else 200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        self.send_header("Access-Control-Allow-Origin", "*")
        if range_header:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()

        with path.open("rb") as fh:
            fh.seek(start)
            remaining = length
            while remaining > 0:
                chunk = fh.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)


INDEX_HTML = """<!doctype html>
<html lang="vi">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Siri Voice TTS</title>
<style>
  :root {
    --bg:#0b0d12; --panel:#141821; --panel-2:#1a2030; --line:#252c3b;
    --text:#e9edf5; --muted:#93a0b5; --accent:#5b8cff; --accent-2:#3f6fe0;
    --ok:#4ade80; --danger:#ff7b72; color-scheme: dark;
  }
  @media (prefers-color-scheme: light) {
    :root { --bg:#eef1f6; --panel:#fff; --panel-2:#f6f8fc; --line:#dde3ec;
            --text:#131722; --muted:#5f6b7d; color-scheme: light; }
  }
  * { box-sizing: border-box; }
  body { margin:0; background:radial-gradient(1200px 600px at 50% -10%, rgba(91,140,255,.12), transparent 60%), var(--bg);
         color:var(--text); font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; }
  main { max-width:740px; margin:40px auto 60px; padding:0 18px; }
  header { display:flex; align-items:center; gap:12px; margin-bottom:18px; }
  h1 { font-size:20px; margin:0; letter-spacing:-.2px; }
  .pill { margin-left:auto; font-size:12px; color:var(--muted); background:var(--panel);
          border:1px solid var(--line); padding:5px 10px; border-radius:999px; white-space:nowrap; }
  .docs-link { font-size:12px; color:var(--accent); text-decoration:none; background:var(--panel);
               border:1px solid var(--line); padding:5px 10px; border-radius:999px; white-space:nowrap; }
  .docs-link:hover { border-color:var(--accent); }
  .card { background:var(--panel); border:1px solid var(--line); border-radius:16px;
          padding:18px; box-shadow:0 10px 30px rgba(0,0,0,.18); }
  label { display:block; font-size:12px; color:var(--muted); margin-bottom:6px;
          text-transform:uppercase; letter-spacing:.06em; }
  textarea { width:100%; min-height:132px; resize:vertical; padding:13px 14px; border-radius:12px;
             border:1px solid var(--line); background:var(--panel-2); color:inherit; font:inherit;
             outline:none; transition:border-color .15s; }
  textarea:focus { border-color:var(--accent); }
  .hint { display:flex; gap:10px; justify-content:space-between; color:var(--muted);
          font-size:12px; margin-top:6px; min-height:16px; }
  .hint .filtered { color:var(--ok); }
  .grid { display:grid; gap:14px; margin-top:14px; }
  .controls { grid-template-columns:1fr; }
  @media (min-width:640px) { .controls { grid-template-columns:1.1fr 1fr; } }
  select { width:100%; padding:10px 12px; border-radius:10px; border:1px solid var(--line);
           background:var(--panel-2); color:inherit; font:inherit; outline:none; }
  select:focus { border-color:var(--accent); }
  .sliders { display:grid; grid-template-columns:repeat(3,1fr); gap:12px; }
  .slider label { margin-bottom:2px; }
  .slider .val { float:right; color:var(--text); text-transform:none; letter-spacing:0; }
  input[type=range] { width:100%; accent-color:var(--accent); margin:4px 0 0; }
  .row { display:flex; gap:9px; flex-wrap:wrap; margin-top:16px; }
  button { padding:10px 16px; border-radius:10px; border:1px solid var(--line); background:var(--panel-2);
           color:var(--text); font:inherit; font-weight:600; cursor:pointer; transition:filter .15s, opacity .15s; }
  button:hover:not(:disabled) { filter:brightness(1.15); }
  button:disabled { opacity:.45; cursor:default; }
  button.primary { background:linear-gradient(180deg,var(--accent),var(--accent-2));
                   border-color:transparent; color:#fff; }
  button.danger { color:var(--danger); }
  .grow { flex:1; }
  audio { width:100%; margin-top:16px; }
  .status { margin-top:10px; font-size:13px; color:var(--muted); min-height:20px; }
  .status.error { color:var(--danger); }
  .status.ok { color:var(--ok); }
  .recent { margin-top:18px; border-top:1px solid var(--line); padding-top:14px; display:none; }
  .recent h2 { font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:.06em;
               margin:0 0 8px; font-weight:600; }
  .item { display:flex; align-items:center; gap:10px; padding:8px 10px; border-radius:10px; }
  .item:hover { background:var(--panel-2); }
  .item .txt { flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .item .meta { color:var(--muted); font-size:12px; white-space:nowrap; }
  .item button { padding:6px 10px; font-size:13px; font-weight:500; }
  a.dl { color:var(--muted); font-size:12px; text-decoration:none; }
  a.dl:hover { color:var(--accent); }
  .voices-card { margin-top:16px; }
  .voices-card h2 { font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:.06em;
                    margin:0 0 8px; font-weight:600; }
  .vrow { display:flex; align-items:center; gap:11px; padding:9px 10px; border-radius:10px; }
  .vrow:hover { background:var(--panel-2); }
  .vrow .dot { width:8px; height:8px; border-radius:50%; background:var(--line); flex:none; }
  .vrow.default .dot { background:var(--ok); }
  .vrow .name { flex:1; min-width:0; }
  .vrow .name small { display:block; color:var(--muted); font-size:12px; }
  .vrow button { padding:6px 12px; font-size:13px; font-weight:500; flex:none; }
</style>
<main>
  <header>
    <h1>Siri Voice TTS</h1>
    <a class="docs-link" href="/guide" title="Bật thêm giọng Siri trong System Settings">Hướng dẫn</a>
    <a class="docs-link" href="/docs" title="API docs, OpenAPI, llms.txt">API docs ↗</a>
    <span class="pill" id="defaultPill">đang tải…</span>
  </header>

  <div class="card">
    <label for="text">Nội dung</label>
    <textarea id="text" autofocus>Xin chào, đây là bản tin thử nghiệm lúc chín giờ tối.</textarea>
    <div class="hint">
      <span id="counter">0 ký tự</span>
      <span class="filtered" id="filtered"></span>
    </div>

    <div class="grid controls">
      <div>
        <label for="voice">Giọng</label>
        <select id="voice"></select>
      </div>
      <div class="sliders">
        <div class="slider"><label>Speed <span class="val" id="speedVal">1.00</span></label>
          <input id="speed" type="range" min="0.25" max="4" step="0.05" value="1"></div>
        <div class="slider"><label>Pitch <span class="val" id="pitchVal">1.00</span></label>
          <input id="pitch" type="range" min="0.5" max="2" step="0.05" value="1"></div>
        <div class="slider"><label>Volume <span class="val" id="volumeVal">1.00</span></label>
          <input id="volume" type="range" min="0" max="1" step="0.05" value="1"></div>
      </div>
    </div>

    <div class="row">
      <button id="generate" class="primary">Tạo MP3</button>
      <button id="speak">Phát trên máy</button>
      <button id="stop" class="danger">Dừng</button>
      <button id="download" class="grow" disabled>Tải mp3</button>
    </div>

    <audio id="player" controls></audio>
    <div class="status" id="status"></div>

    <div class="recent" id="recent">
      <h2>Gần đây</h2>
      <div id="recentList"></div>
    </div>
  </div>

  <div class="card voices-card">
    <h2>Giọng đã tải — nghe thử</h2>
    <div id="voiceTests"></div>
  </div>
</main>
<script>
const $ = (id) => document.getElementById(id);
const state = { blob: null, blobUrl: null, recent: [], voices: [], defaultVoice: null };

function status(msg, kind) {
  const el = $('status');
  el.textContent = msg || '';
  el.className = 'status' + (kind ? ' ' + kind : '');
}

function updateCounter() {
  const text = $('text').value;
  const slashes = (text.match(/[/\\uFF0F\\u2044\\u2215]/g) || []).length;
  $('counter').textContent = text.length + ' ký tự';
  $('filtered').textContent = slashes ? 'tự lọc ' + slashes + ' ký tự /' : '';
}

function currentVoice() {
  const opt = $('voice').selectedOptions[0];
  if (!opt) return {};
  return { voice: opt.value, lang: opt.dataset.lang || '' };
}

async function loadVoices() {
  const pill = $('defaultPill');
  try {
    const res = await fetch('/voices');
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || res.statusText);
    state.voices = data.voices || [];
    state.defaultVoice = state.voices.find(v => v.default) || state.voices[0] || null;
    $('voice').innerHTML = '';
    for (const v of state.voices) {
      const opt = document.createElement('option');
      opt.value = v.name;
      opt.dataset.lang = v.language || '';
      const parts = [];
      if (v.siriVoice) parts.push(v.siriVoice);
      parts.push(v.name);
      if (v.default) parts.push('mặc định');
      opt.textContent = parts.join(' · ');
      opt.title = v.languageLabel || v.language || '';
      $('voice').appendChild(opt);
    }
    if (state.defaultVoice) $('voice').value = state.defaultVoice.name;
    pill.textContent = state.defaultVoice
      ? (state.defaultVoice.siriVoice || state.defaultVoice.name) + ' · ' +
        (state.defaultVoice.languageLabel || state.defaultVoice.language || '')
      : 'chưa có voice';
    renderVoiceTests();
  } catch (e) {
    pill.textContent = 'lỗi tải voices';
    status('Không tải được danh sách voice: ' + e.message, 'error');
  }
}

function renderVoiceTests() {
  const box = $('voiceTests');
  box.innerHTML = '';
  for (const v of state.voices) {
    const row = document.createElement('div');
    row.className = 'vrow' + (v.default ? ' default' : '');
    const dot = document.createElement('span');
    dot.className = 'dot';
    const name = document.createElement('div');
    name.className = 'name';
    const strong = document.createElement('strong');
    strong.textContent = v.siriVoice || v.name;
    const small = document.createElement('small');
    const gender = v.gender === 'male' ? 'nam' : v.gender === 'female' ? 'nữ' : v.gender;
    small.textContent = [v.name, v.languageLabel || v.language, gender].filter(Boolean).join(' · ');
    name.append(strong, small);
    const btn = document.createElement('button');
    btn.textContent = 'Nghe thử';
    btn.onclick = async () => {
      btn.disabled = true;
      btn.textContent = 'Đang phát…';
      let duration = 1.5;
      try {
        const res = await fetch('/api/speak', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            text: $('text').value, voice: v.name, lang: v.language,
            speed: +$('speed').value, pitch: +$('pitch').value, volume: +$('volume').value
          })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || res.statusText);
        duration = data.duration || duration;
        status(`Đang phát ${v.siriVoice || v.name} · ${duration.toFixed(2)}s`, 'ok');
        addRecent({ text: $('text').value.trim(), voice: v.name, duration, url: data.url, id: data.id });
      } catch (e) {
        status('Lỗi: ' + e.message, 'error');
      } finally {
        setTimeout(() => {
          btn.disabled = false;
          btn.textContent = 'Nghe thử';
        }, Math.max(900, duration * 1000));
      }
    };
    row.append(dot, name, btn);
    box.appendChild(row);
  }
}

function payload() {
  const v = currentVoice();
  return {
    text: $('text').value,
    voice: v.voice,
    lang: v.lang,
    speed: +$('speed').value,
    pitch: +$('pitch').value,
    volume: +$('volume').value
  };
}

function setBusy(busy, label) {
  $('generate').disabled = !!busy;
  $('speak').disabled = !!busy;
  $('generate').textContent = busy === 'gen' ? (label || 'Đang tạo…') : 'Tạo MP3';
  $('speak').textContent = busy === 'speak' ? 'Đang phát…' : 'Phát trên máy';
}

function addRecent(item) {
  state.recent.unshift(item);
  state.recent = state.recent.slice(0, 5);
  const box = $('recent');
  const list = $('recentList');
  list.innerHTML = '';
  for (const it of state.recent) {
    const row = document.createElement('div');
    row.className = 'item';
    const txt = document.createElement('span');
    txt.className = 'txt';
    txt.textContent = it.text.length > 46 ? it.text.slice(0, 46) + '…' : it.text;
    const meta = document.createElement('span');
    meta.className = 'meta';
    meta.textContent = (it.voice || '') + ' · ' + it.duration.toFixed(2) + 's';
    const playBtn = document.createElement('button');
    playBtn.textContent = 'Nghe';
    playBtn.onclick = () => { $('player').src = it.url; $('player').play().catch(() => {}); };
    const dl = document.createElement('a');
    dl.className = 'dl';
    dl.href = it.url;
    dl.download = 'siri-' + (it.id || 'audio') + '.mp3';
    dl.textContent = 'mp3';
    row.append(txt, meta, playBtn, dl);
    list.appendChild(row);
  }
  box.style.display = 'block';
}

async function generate() {
  const body = payload();
  if (!body.text.trim()) { status('Chưa có nội dung', 'error'); return; }
  setBusy('gen');
  status('Đang tổng hợp…');
  const started = performance.now();
  try {
    const res = await fetch('/api/tts', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.error || res.statusText);
    }
    const blob = await res.blob();
    if (state.blobUrl) URL.revokeObjectURL(state.blobUrl);
    state.blob = blob;
    state.blobUrl = URL.createObjectURL(blob);
    $('player').src = state.blobUrl;
    $('download').disabled = false;
    const voice = res.headers.get('X-Voice') || body.voice || '';
    const duration = parseFloat(res.headers.get('X-Duration') || '0');
    const id = res.headers.get('X-Audio-Id') || '';
    const elapsed = (performance.now() - started) / 1000;
    status(`Xong · ${voice} · ${duration.toFixed(2)}s · ${(blob.size / 1024).toFixed(1)} KB · ${elapsed.toFixed(2)}s`, 'ok');
    addRecent({ text: body.text.trim(), voice, duration, url: '/audio/' + id + '.mp3', id });
    $('player').play().catch(() => {});
  } catch (e) {
    status('Lỗi: ' + e.message, 'error');
  } finally {
    setBusy(null);
  }
}

async function speak() {
  const body = payload();
  if (!body.text.trim()) { status('Chưa có nội dung', 'error'); return; }
  setBusy('speak');
  status('Đang phát trên loa máy…');
  try {
    const res = await fetch('/api/speak', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || res.statusText);
    status(`Đang phát · ${data.voice} · ${data.duration.toFixed(2)}s`, 'ok');
    addRecent({ text: body.text.trim(), voice: data.voice, duration: data.duration, url: data.url, id: data.id });
  } catch (e) {
    status('Lỗi: ' + e.message, 'error');
  } finally {
    setBusy(null);
  }
}

async function stop() {
  await fetch('/api/stop', { method: 'POST' });
  $('player').pause();
  status('Đã dừng');
}

$('generate').onclick = generate;
$('speak').onclick = speak;
$('stop').onclick = stop;
$('download').onclick = () => {
  if (!state.blobUrl) return;
  const a = document.createElement('a');
  const snippet = $('text').value.trim().slice(0, 24).replace(/[^\\p{L}\\p{N}]+/gu, '-') || 'siri';
  a.href = state.blobUrl;
  a.download = snippet + '.mp3';
  a.click();
};
$('text').addEventListener('input', updateCounter);
for (const id of ['speed', 'pitch', 'volume']) {
  $(id).addEventListener('input', () => { $(id + 'Val').textContent = (+$(id).value).toFixed(2); });
}
document.addEventListener('keydown', (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') { e.preventDefault(); generate(); }
  if (e.key === 'Escape') stop();
});
updateCounter();
loadVoices();
</script>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Siri voice TTS API")
    parser.add_argument("--host", default=os.environ.get("TTS_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("TTS_PORT", "8790")))
    args = parser.parse_args()

    binary = Path(os.environ.get("TTS_BIN", DEFAULT_BIN))
    if not binary.exists():
        raise SystemExit(f"siritts binary not found at {binary}. Run `make` first.")
    if not shutil.which("afplay"):
        print("warning: afplay not found; /api/speak will not play audio")
    if not shutil.which("ffmpeg"):
        print("warning: ffmpeg not found; speed != 1.0 will fail (brew install ffmpeg)")

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    print(f"Siri TTS API listening on http://{args.host}:{args.port}")
    print(f"  demo      http://{args.host}:{args.port}/")
    print(f"  generate  curl -X POST http://{args.host}:{args.port}/api/tts -d '{{\"text\":\"Xin chào\"}}' -o out.mp3")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
