"""Static documentation served by the API: /docs, /openapi.json, /llms.txt."""

from __future__ import annotations

OPENAPI = {
    "openapi": "3.1.0",
    "info": {
        "title": "Siri Voice TTS",
        "version": "1.2.0",
        "description": (
            "Local API that renders text to MP3 with the macOS Siri voices "
            "(Siri Voice 1-4) through the SiriTTSService daemon. "
            "Slashes are stripped from text before synthesis."
        ),
    },
    "servers": [{"url": "http://127.0.0.1:8790", "description": "local"}],
    "paths": {
        "/health": {
            "get": {
                "summary": "Service status",
                "operationId": "health",
                "responses": {
                    "200": {
                        "description": "OK",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Health"}}},
                    }
                },
            }
        },
        "/voices": {
            "get": {
                "summary": "List downloaded voices",
                "operationId": "listVoices",
                "responses": {
                    "200": {
                        "description": "Downloaded voices and the current default",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/VoiceList"}}},
                    }
                },
            }
        },
        "/api/tts": {
            "post": {
                "summary": "Synthesize text to MP3",
                "operationId": "synthesize",
                "requestBody": {
                    "required": True,
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/TTSRequest"}}},
                },
                "responses": {
                    "200": {
                        "description": "MP3 audio",
                        "headers": {
                            "X-Voice": {"schema": {"type": "string"}, "description": "Resolved voice name"},
                            "X-Duration": {"schema": {"type": "number"}, "description": "Seconds"},
                            "X-Audio-Id": {"schema": {"type": "string"}, "description": "Id under /audio/"},
                            "X-Chars": {"schema": {"type": "integer"}, "description": "Characters after filtering"},
                            "X-Speed": {"schema": {"type": "number"}, "description": "Applied playback speed"},
                        },
                        "content": {"audio/mpeg": {"schema": {"type": "string", "format": "binary"}}},
                    },
                    "422": {
                        "description": "Synthesis failed (unknown voice, empty text, ...)",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}},
                    },
                },
            }
        },
        "/api/tts/url": {
            "post": {
                "summary": "Synthesize and return metadata plus a URL",
                "operationId": "synthesizeUrl",
                "requestBody": {
                    "required": True,
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/TTSRequest"}}},
                },
                "responses": {
                    "200": {
                        "description": "Audio stored under /audio/",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/TTSResult"}}},
                    },
                    "422": {
                        "description": "Synthesis failed",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}},
                    },
                },
            }
        },
        "/api/speak": {
            "post": {
                "summary": "Synthesize and play on the Mac speakers",
                "operationId": "speak",
                "requestBody": {
                    "required": True,
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/TTSRequest"}}},
                },
                "responses": {
                    "200": {
                        "description": "Playback started",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/TTSResult"}}},
                    },
                    "422": {
                        "description": "Synthesis failed",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}},
                    },
                },
            }
        },
        "/api/stop": {
            "post": {
                "summary": "Stop playback started by /api/speak",
                "operationId": "stop",
                "responses": {
                    "200": {
                        "description": "Stopped or already idle",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/StopResult"}}},
                    }
                },
            }
        },
        "/audio/{name}": {
            "get": {
                "summary": "Download a generated MP3 (Range supported)",
                "operationId": "audio",
                "parameters": [
                    {
                        "name": "name",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string"},
                        "description": "e.g. <id>.mp3",
                    }
                ],
                "responses": {
                    "200": {
                        "description": "File",
                        "content": {"audio/mpeg": {"schema": {"type": "string", "format": "binary"}}},
                    },
                    "206": {"description": "Partial content"},
                    "404": {"description": "Not found"},
                },
            }
        },
    },
    "components": {
        "schemas": {
            "TTSRequest": {
                "type": "object",
                "required": ["text"],
                "properties": {
                    "text": {"type": "string", "maxLength": 5000, "description": "Text to read. '/' is stripped."},
                    "voice": {
                        "type": "string",
                        "description": "Siri Voice 1-4, voice name (vi-VN-B), 'Linh', or empty for the default.",
                    },
                    "lang": {"type": "string", "description": "e.g. vi-VN or vi-VN-u-sd-vnct; defaults to the voice."},
                    "speed": {
                        "type": "number",
                        "default": 1.0,
                        "minimum": 0.25,
                        "maximum": 4.0,
                        "description": "Playback speed; pitch is preserved (ffmpeg atempo).",
                    },
                    "rate": {
                        "type": "number",
                        "minimum": 0.25,
                        "maximum": 4.0,
                        "deprecated": True,
                        "description": "Deprecated alias of speed. The daemon's own rate has a dead zone (1.0-2.0).",
                    },
                    "pitch": {"type": "number", "default": 1.0, "minimum": 0.5, "maximum": 2.0},
                    "volume": {"type": "number", "default": 1.0, "minimum": 0.0, "maximum": 1.0},
                },
            },
            "TTSResult": {
                "type": "object",
                "properties": {
                    "ok": {"type": "boolean"},
                    "id": {"type": "string"},
                    "url": {"type": "string", "description": "Relative URL under /audio/"},
                    "file": {"type": "string", "description": "Server-local path"},
                    "voice": {"type": "string"},
                    "language": {"type": "string"},
                    "duration": {"type": "number", "description": "Seconds"},
                    "sampleRate": {"type": "integer"},
                    "chunks": {"type": "integer"},
                    "chars": {"type": "integer"},
                },
            },
            "Voice": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "language": {"type": "string"},
                    "languageLabel": {"type": "string"},
                    "siriVoice": {"type": "string", "description": "e.g. Siri Voice 2"},
                    "gender": {"type": "string"},
                    "default": {"type": "boolean"},
                    "description": {"type": "string"},
                },
            },
            "VoiceList": {
                "type": "object",
                "properties": {
                    "ok": {"type": "boolean"},
                    "default": {"$ref": "#/components/schemas/Voice"},
                    "voices": {"type": "array", "items": {"$ref": "#/components/schemas/Voice"}},
                },
            },
            "Health": {
                "type": "object",
                "properties": {
                    "ok": {"type": "boolean"},
                    "binary": {"type": "string"},
                    "voices": {"type": "integer"},
                    "defaultVoice": {"$ref": "#/components/schemas/Voice"},
                },
            },
            "StopResult": {
                "type": "object",
                "properties": {"ok": {"type": "boolean"}, "stopped": {"type": "boolean"}},
            },
            "Error": {
                "type": "object",
                "properties": {"ok": {"type": "boolean"}, "error": {"type": "string"}},
            },
        }
    },
}

LLMS_TXT = """\
# Siri Voice TTS (macOS)

Local API: http://127.0.0.1:8790
OpenAPI: http://127.0.0.1:8790/openapi.json

## Use it
1. GET /voices            -> downloaded voices; use `name` + `language`.
2. POST /api/tts          -> audio/mpeg bytes (mp3).
3. POST /api/tts/url      -> JSON {id, url, voice, duration, ...}.
4. POST /api/speak        -> render + play on the Mac speakers.
5. POST /api/stop         -> stop playback.

## Request (POST, JSON)
{ "text": "Xin chào", "voice": "Siri Voice 3", "speed": 1.0, "pitch": 1.0, "volume": 1.0 }
- text: required, <= 5000 chars, '/' is stripped before synthesis.
- voice: "Siri Voice 1".."Siri Voice 4", a voice name like "vi-VN-B", "Linh", or omit for the default.
- lang: optional, e.g. "vi-VN" or "vi-VN-u-sd-vnct"; strongly recommended alongside a voice name.
- speed 0.25-4.0 (1.0, pitch preserved), pitch 0.5-2.0 (1.0), volume 0-1 (1.0).
- `rate` is a deprecated alias of `speed` (the daemon's own rate is not linear).

## Example
curl -X POST http://127.0.0.1:8790/api/tts -H 'Content-Type: application/json' \\
  -d '{"text":"Xin chào","voice":"Siri Voice 2"}' -o out.mp3

## Notes
- Errors: 400 bad JSON, 422 cannot synthesize, 404 missing file/route, 504 timeout.
- Synthesis is serialized; expect roughly 4-5x faster than realtime.
- Generated files: GET /audio/<id>.mp3 (HTTP Range supported).
- Stop the server: ./scripts/tts.sh stop
"""

DOCS_HTML = """<!doctype html>
<html lang="vi">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>API docs — Siri Voice TTS</title>
<style>
  :root { --bg:#0b0d12; --panel:#141821; --panel-2:#1a2030; --line:#252c3b;
          --text:#e9edf5; --muted:#93a0b5; --accent:#5b8cff; --ok:#4ade80; --danger:#ff7b72;
          color-scheme: dark; }
  @media (prefers-color-scheme: light) {
    :root { --bg:#eef1f6; --panel:#fff; --panel-2:#f6f8fc; --line:#dde3ec;
            --text:#131722; --muted:#5f6b7d; color-scheme: light; }
  }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--text);
         font:15px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; }
  .wrap { max-width:860px; margin:0 auto; padding:36px 20px 80px; }
  header { display:flex; align-items:center; gap:12px; margin-bottom:8px; }
  h1 { font-size:22px; margin:0; letter-spacing:-.2px; }
  .nav { margin-left:auto; display:flex; gap:8px; flex-wrap:wrap; }
  .nav a { color:var(--muted); text-decoration:none; font-size:13px; padding:6px 10px;
           border:1px solid var(--line); border-radius:999px; background:var(--panel); }
  .nav a:hover { color:var(--text); border-color:var(--accent); }
  .sub { color:var(--muted); margin:0 0 26px; }
  h2 { font-size:16px; margin:34px 0 10px; }
  h3 { font-size:14px; margin:22px 0 8px; color:var(--muted); text-transform:uppercase;
       letter-spacing:.06em; }
  p { margin:8px 0; }
  code { font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:13px;
         background:var(--panel-2); border:1px solid var(--line); border-radius:5px; padding:1px 5px; }
  pre { background:var(--panel-2); border:1px solid var(--line); border-radius:12px;
        padding:14px 16px; overflow:auto; margin:10px 0; }
  pre code { background:none; border:0; padding:0; font-size:12.5px; line-height:1.55; }
  table { width:100%; border-collapse:collapse; margin:10px 0; font-size:14px; }
  th, td { text-align:left; padding:9px 10px; border-bottom:1px solid var(--line); vertical-align:top; }
  th { color:var(--muted); font-weight:600; font-size:12px; text-transform:uppercase; letter-spacing:.05em; }
  td code { white-space:nowrap; }
  .card { background:var(--panel); border:1px solid var(--line); border-radius:14px; padding:16px 18px; margin:12px 0; }
  .tag { display:inline-block; font-size:11px; font-weight:700; letter-spacing:.04em;
         padding:2px 7px; border-radius:6px; background:rgba(91,140,255,.15); color:var(--accent); }
  .tag.get { background:rgba(74,222,128,.14); color:var(--ok); }
  .tag.post { background:rgba(91,140,255,.15); color:var(--accent); }
  ul { margin:8px 0; padding-left:22px; }
  li { margin:4px 0; }
  a { color:var(--accent); }
  .note { border-left:3px solid var(--accent); padding:6px 14px; background:var(--panel);
          border-radius:0 10px 10px 0; color:var(--muted); }
</style>
<div class="wrap">
  <header>
    <h1>API docs</h1>
    <nav class="nav">
      <a href="/">← UI test</a>
      <a href="/guide">Hướng dẫn</a>
      <a href="/openapi.json">openapi.json</a>
      <a href="/llms.txt">llms.txt</a>
    </nav>
  </header>
  <p class="sub">Siri Voice TTS · <code>http://127.0.0.1:8790</code> · macOS Siri Voice 1–4 → MP3</p>

  <h2 id="start">Bắt đầu trong 30 giây</h2>
  <pre><code>curl -s http://127.0.0.1:8790/voices | python3 -m json.tool     # xem giọng đã tải
curl -X POST http://127.0.0.1:8790/api/tts \\
  -H 'Content-Type: application/json' \\
  -d '{"text":"Xin chào, đây là Siri Voice 3.","voice":"Siri Voice 3"}' \\
  -o out.mp3</code></pre>

  <h2 id="endpoints">Endpoints</h2>
  <table>
    <tr><th>Method</th><th>Path</th><th>Kết quả</th></tr>
    <tr><td><span class="tag get">GET</span></td><td><code>/health</code></td><td>trạng thái, số voice, voice mặc định</td></tr>
    <tr><td><span class="tag get">GET</span></td><td><code>/voices</code></td><td>voice đã tải + nhãn <code>Siri Voice N</code>, <code>languageLabel</code></td></tr>
    <tr><td><span class="tag post">POST</span></td><td><code>/api/tts</code></td><td><code>audio/mpeg</code> + header <code>X-Voice</code>, <code>X-Duration</code>, <code>X-Audio-Id</code>, <code>X-Chars</code></td></tr>
    <tr><td><span class="tag post">POST</span></td><td><code>/api/tts/url</code></td><td>JSON: <code>id, url, voice, language, duration, chars</code></td></tr>
    <tr><td><span class="tag post">POST</span></td><td><code>/api/speak</code></td><td>tạo mp3 và phát qua loa máy</td></tr>
    <tr><td><span class="tag post">POST</span></td><td><code>/api/stop</code></td><td>dừng phát</td></tr>
    <tr><td><span class="tag get">GET</span></td><td><code>/audio/&lt;id&gt;.mp3</code></td><td>tải/phát file đã tạo (Range OK)</td></tr>
  </table>

  <h2 id="request">Body của POST</h2>
  <table>
    <tr><th>Field</th><th>Kiểu</th><th>Mặc định</th><th>Ghi chú</th></tr>
    <tr><td><code>text</code></td><td>string</td><td>—</td><td>bắt buộc, ≤ 5000 ký tự; <code>/</code> bị lọc tự động</td></tr>
    <tr><td><code>voice</code></td><td>string</td><td>giọng Siri đang chọn</td><td><code>Siri Voice 1..4</code>, <code>vi-VN-A..D</code>, <code>Linh</code></td></tr>
    <tr><td><code>lang</code></td><td>string</td><td>theo voice</td><td><code>vi-VN</code>, <code>vi-VN-u-sd-vnct</code>, <code>en-US</code></td></tr>
    <tr><td><code>speed</code></td><td>number</td><td>1.0</td><td>0.25–4.0, giữ nguyên cao độ (atempo)</td></tr>
    <tr><td><code>rate</code></td><td>number</td><td>—</td><td><em>deprecated</em> — alias cũ của <code>speed</code></td></tr>
    <tr><td><code>pitch</code></td><td>number</td><td>1.0</td><td>0.5–2.0</td></tr>
    <tr><td><code>volume</code></td><td>number</td><td>1.0</td><td>0–1</td></tr>
  </table>

  <h2 id="examples">Ví dụ</h2>
  <h3>Gen mp3 với giọng cụ thể</h3>
  <pre><code>curl -X POST http://127.0.0.1:8790/api/tts \\
  -H 'Content-Type: application/json' \\
  -d '{"text":"Đây là giọng Siri số hai.","voice":"Siri Voice 2","speed":1.15,"volume":0.9}' \\
  -o voice2.mp3

curl -D - -o voice4.mp3 -X POST http://127.0.0.1:8790/api/tts \\
  -H 'Content-Type: application/json' \\
  -d '{"text":"Đây là giọng Siri số bốn.","voice":"vi-VN-D","lang":"vi-VN-u-sd-vnct"}'</code></pre>

  <h3>Lấy URL + metadata</h3>
  <pre><code>curl -s -X POST http://127.0.0.1:8790/api/tts/url \\
  -H 'Content-Type: application/json' -d '{"text":"Kiểm tra URL."}'
# {"ok":true,"id":"e536…","url":"/audio/e536….mp3","voice":"vi-VN-C","duration":1.57,…}</code></pre>

  <h3>Phát trên loa máy</h3>
  <pre><code>curl -s -X POST http://127.0.0.1:8790/api/speak \\
  -H 'Content-Type: application/json' -d '{"text":"Đang phát thử.","voice":"Siri Voice 1"}'
curl -s -X POST http://127.0.0.1:8790/api/stop</code></pre>

  <h3>Text dài từ file</h3>
  <pre><code>python3 -c 'import json,sys; print(json.dumps({"text": open(sys.argv[1]).read()}))' bai.txt \\
  | curl -X POST http://127.0.0.1:8790/api/tts -H 'Content-Type: application/json' \\
      --data-binary @- -o bai.mp3</code></pre>

  <h2 id="agent">Cho agent điều khiển</h2>
  <div class="card">
    <p>Luồng gợi ý cho một agent (LLM/tool-calling):</p>
    <ul>
      <li>Gọi <code>GET /voices</code> một lần, map <code>siriVoice</code> → <code>{name, language}</code>; đừng đoán mã voice.</li>
      <li>Khi user nói “giọng 2”, gửi <code>{"voice":"Siri Voice 2"}</code>; nếu dùng mã, gửi kèm <code>lang</code> tương ứng.</li>
      <li>Chọn <code>/api/tts/url</code> nếu agent chỉ cần metadata/URL; chọn <code>/api/tts</code> nếu cần bytes mp3.</li>
      <li>Không tự lọc <code>/</code> — server đã lọc; đừng gửi text rỗng sau khi lọc.</li>
      <li>Đổi tốc độ bằng <code>speed</code> (0.25–4.0, giữ cao độ); đừng dùng <code>rate</code> vì là alias cũ.</li>
      <li>Xử lý lỗi: <code>422</code> kèm <code>error</code> (voice chưa tải, text rỗng, speed ngoài khoảng, timeout…).</li>
    </ul>
    <p>Schema function-calling tối giản:</p>
    <pre><code>{
  "name": "siri_tts",
  "description": "Render text to MP3 with a macOS Siri voice.",
  "parameters": {
    "type": "object",
    "required": ["text"],
    "properties": {
      "text":   {"type": "string", "description": "max 5000 chars"},
      "voice":  {"type": "string", "description": "Siri Voice 1-4 or vi-VN-A..D"},
      "lang":   {"type": "string", "description": "e.g. vi-VN"},
      "speed":  {"type": "number", "default": 1.0},
      "pitch":  {"type": "number", "default": 1.0},
      "volume": {"type": "number", "default": 1.0}
    }
  }
}</code></pre>
    <p>Python:</p>
    <pre><code>import requests

r = requests.post("http://127.0.0.1:8790/api/tts", json={
    "text": "Xin chào từ agent.",
    "voice": "Siri Voice 3",
}, timeout=120)
r.raise_for_status()
open("agent.mp3", "wb").write(r.content)
print(r.headers["X-Voice"], r.headers["X-Duration"])</code></pre>
    <p>JavaScript:</p>
    <pre><code>const res = await fetch("http://127.0.0.1:8790/api/tts", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ text: "Xin chào", voice: "Siri Voice 2" })
});
if (!res.ok) throw new Error((await res.json()).error);
const buf = Buffer.from(await res.arrayBuffer());</code></pre>
  </div>

  <h2 id="errors">Lỗi &amp; lưu ý</h2>
  <table>
    <tr><th>Mã</th><th>Ý nghĩa</th><th>Cách xử lý</th></tr>
    <tr><td><code>400</code></td><td>body không phải JSON</td><td>gửi <code>Content-Type: application/json</code></td></tr>
    <tr><td><code>422</code></td><td>không tổng hợp được</td><td>đọc <code>error</code>; kiểm tra voice đã tải</td></tr>
    <tr><td><code>404</code></td><td>route/file không tồn tại</td><td>kiểm tra id trong <code>/audio/</code></td></tr>
    <tr><td><code>504</code></td><td>timeout khi tổng hợp</td><td>chia nhỏ text rồi thử lại</td></tr>
  </table>
  <p class="note">Tổng hợp chạy tuần tự (~4–5× nhanh hơn thời lượng audio). Giọng mới cài trong
  System Settings → Siri → Voice sẽ xuất hiện ở <code>/voices</code> ngay, không cần restart server.</p>

  <p style="margin-top:30px"><a href="/openapi.json">OpenAPI 3.1</a> ·
     <a href="/llms.txt">llms.txt</a> · <a href="/guide">Hướng dẫn bật voice</a> ·
     <a href="/">UI test</a></p>
</div>
</html>
"""
