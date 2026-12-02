# Siri Voice TTS (macOS)

API nội bộ để **tạo mp3 bằng giọng Siri** (Siri Voice 1–4) trên macOS và **phát lại**.
`say` và `AVSpeechSynthesizer` không truy cập được giọng Siri, nên project này gọi trực tiếp
daemon `com.apple.sirittsd` qua private framework `SiriTTSService`.

Máy hiện tại đang cấu hình Siri Voice 3 (`vi-VN-C`, neural/premium).

> **Bắt đầu nhanh:** [docs/QUICKSTART.md](docs/QUICKSTART.md) — start app bằng script, ví dụ
> `curl` để tạo mp3/wav, chọn giọng, xem header, phát trên loa và xử lý lỗi.

> **Chỉ hỗ trợ macOS.** App gọi daemon `SiriTTSService` của Apple nên không có bản Windows/Linux.
> Bạn dùng Windows vui lòng tìm repo khác nhé :D

```
text ──► sirittsd (Siri TTS) ──► Opus/PCM ──► WAV ──► mp3 ──► /api/tts | /api/speak
```

## Yêu cầu

- macOS có Siri và giọng đã tải về: **System Settings → Apple Intelligence & Siri → Voice**
  (chọn ngôn ngữ, ví dụ Tiếng Việt, rồi chọn giọng 1–4).
- Xcode Command Line Tools (`xcode-select --install`).
- `libopus` để giải mã luồng âm thanh: `brew install opus`
- `ffmpeg` (hoặc `lame`) để encode mp3: `brew install ffmpeg`

## Bật thêm giọng Siri

Mở **System Settings → Apple Intelligence & Siri → Voice**, chọn ngôn ngữ (ví dụ Tiếng Việt)
rồi bấm tải các voice:

<img src="docs/img/siri-voice-list.png" width="560" alt="Danh sách giọng Siri trong System Settings: Linh Enhanced, Siri Voice 1/2, Vietnamese (Can Tho) Voice 3/4">

- ☁︎ = chưa tải (bấm để tải); “Using 59,8 MB” = đã tải.
- Voice 3/4 nằm dưới nhóm **Vietnamese (Can Tho, Vietnam)** — vẫn là tiếng Việt, app tự nhận đúng.
- Dấu ✓ là giọng Siri đang dùng; các voice khác vẫn gọi được qua app.

<img src="docs/img/siri-voice-detail.png" width="560" alt="Bảng Voice, Rate, Pitch, Speech Volume của tiếng Việt">

Kiểm tra sau khi tải: `./bin/siritts --list-voices`. Khi server chạy, mở
**http://127.0.0.1:8790/guide** để xem hướng dẫn có ảnh và cách xử lý sự cố.

## Cài đặt

```bash
make                      # build bin/siritts
./start.sh                # build + chạy API nền + mở UI http://127.0.0.1:8790/
# hoặc double-click "Siri TTS.command" trong Finder
./bin/siritts --list-voices
```

`./start.sh stop` để dừng, `./start.sh status` để xem trạng thái,
`TTS_NO_OPEN=1 ./start.sh` nếu không muốn tự mở browser.

Kết quả trên máy này:

```
default: vi-VN-u-sd-vnct / vi-VN-C
vi-VN-A    vi-VN               # Siri Voice 1
vi-VN-B    vi-VN               # Siri Voice 2
vi-VN-C    vi-VN-u-sd-vnct     # Siri Voice 3
vi-VN-D    vi-VN-u-sd-vnct     # Siri Voice 4
Simone     en-US
```

## CLI

```bash
# WAV
./bin/siritts --text "Xin chào, đây là giọng Siri Voice 3." --out hello.wav

# MP3 (mặc định 128 kbps, 44.1 kHz)
./bin/siritts --text "Xin chào" --format mp3 --out hello.mp3

# Chọn giọng theo nhãn hoặc tên voice
./bin/siritts --text "Hello" --voice "Siri Voice 3" --format mp3 --out en.mp3
./bin/siritts --text "Xin chào" --voice "Linh"  --format mp3 --out linh.mp3

# Tốc độ / cao độ / âm lượng (speed 1.0 = bình thường, 0.25–4.0, giữ cao độ)
./bin/siritts --text "Tin mới" --speed 1.5 --pitch 1.0 --volume 0.9 --format mp3 --out news.mp3

# Text từ file hoặc stdin, kết quả JSON
echo "Nội dung dài..." | ./bin/siritts --text-file - --format mp3 --out long.mp3 --json
```

Tùy chọn: `--text`, `--text-file -`, `--voice`, `--lang`, `--out`, `--format wav|mp3`,
`--speed`, `--pitch`, `--volume`, `--list-voices`, `--json`, `--keep-slashes`.
`--rate` vẫn nhận nhưng là alias cũ của `--speed` (daemon rate có vùng chết 1.0–2.0 nên
không còn dùng trực tiếp).

### Tự lọc ký tự `/`

Siri đọc dấu `/` thành "slash", nên mặc định CLI bỏ `/` (cùng `／ ⁄ ∕`) và gộp khoảng trắng
trước khi tổng hợp — ví dụ `Mở /Users/ban/báo cáo.pdf` → `Mở Users ban báo cáo.pdf`.
Dùng `--keep-slashes` nếu muốn giữ nguyên.

Không truyền `--voice/--lang` thì dùng đúng giọng Siri đang chọn trong System Settings.

## API

```bash
make run                     # http://127.0.0.1:8790
# hoặc: python3 server/app.py --port 8790
```

| Method | Endpoint | Mô tả |
|---|---|---|
| GET | `/` | trang demo (nghe thử) |
| GET | `/guide` | hướng dẫn bật thêm voice (kèm ảnh System Settings) |
| GET | `/docs` | tài liệu API cho người và agent |
| GET | `/openapi.json` | OpenAPI 3.1 (agent/tool tự sinh client) |
| GET | `/llms.txt` | tóm tắt API dạng text cho LLM |
| GET | `/health` | trạng thái + số voice |
| GET | `/voices` | voice đã tải + nhãn `Siri Voice N`, ngôn ngữ, giọng mặc định |
| POST | `/api/tts` | trả thẳng file **audio/mpeg** |
| POST | `/api/tts/url` | trả JSON kèm URL file mp3 |
| POST | `/api/speak` | tạo mp3 rồi **phát qua loa** (`afplay`) |
| POST | `/api/stop` | dừng phát |
| GET | `/audio/<id>.mp3` | tải/phát file đã tạo (hỗ trợ Range) |

Body JSON cho các endpoint POST:

```json
{ "text": "Xin chào", "voice": "Siri Voice 3", "speed": 1.0, "pitch": 1.0, "volume": 1.0 }
```

`voice` có thể là `Siri Voice 3`, `vi-VN-C`, `Linh`, hoặc bỏ trống để dùng giọng mặc định.
`speed` trong khoảng **0.25–4.0**, giữ nguyên cao độ (xử lý bằng `ffmpeg atempo`);
`rate` là alias cũ của `speed`. Response có `speed` + `duration` sau khi đổi, header `X-Speed`.

```bash
# Tải mp3
curl -X POST http://127.0.0.1:8790/api/tts \
  -H 'Content-Type: application/json' \
  -d '{"text":"Xin chào, đây là bản tin thử nghiệm."}' -o out.mp3

# Lấy URL rồi phát trong trình duyệt
curl -X POST http://127.0.0.1:8790/api/tts/url \
  -H 'Content-Type: application/json' \
  -d '{"text":"Xin chào","speed":1.2}'

# Phát ngay trên máy
curl -X POST http://127.0.0.1:8790/api/speak \
  -H 'Content-Type: application/json' -d '{"text":"Đang phát thử nghiệm."}'

# Dừng
curl -X POST http://127.0.0.1:8790/api/stop
```

Response `/api/tts` kèm header `X-Voice`, `X-Duration`, `X-Audio-Id`, `X-Chars`.

Trang `/` là UI test: chọn giọng (Siri Voice 1–4), kéo Rate/Pitch/Volume, `Tạo MP3` để nghe
trong trình duyệt hoặc `Phát trên máy` để phát qua loa; cuối trang có nút **Nghe thử** cho
từng giọng đã tải. Phím tắt: `⌘/Ctrl + Enter` tạo, `Esc` dừng. Nút **API docs** trên header
mở `/docs` — có bảng endpoint, ví dụ curl/Python/JS, schema function-calling và link
`/openapi.json`, `/llms.txt` để agent tự đọc và điều khiển.

File mp3 được lưu ở `.audio/` (tự dọn, giữ 200 file gần nhất). Request được xử lý tuần tự
để tránh tranh chấp daemon; tốc độ thực tế ~4–5× thời lượng audio.

## Cách hoạt động

1. `dlopen` `/System/Library/PrivateFrameworks/SiriTTSService.framework/SiriTTSService`.
2. Tạo `SiriTTSDaemonSession`, resolve `SiriTTSSynthesisVoice` bằng
   `getSynthesisVoiceMatching:reply:` (ghép language + name).
3. `SiriTTSSynthesisRequest` + `synthesizeWithRequest:didFinish:`; audio trả về theo từng
   chunk qua block `didGenerateAudio`.
4. Chunk là **Opus 48 kHz mono** (giọng neural) hoặc **LPCM** (giọng compact như Linh).
   Opus được giải mã bằng `libopus`, sau đó ghi WAV bằng AudioToolbox.
5. `ffmpeg`/`lame` encode sang mp3; `/api/speak` gọi `afplay`.

## Lưu ý

- Đây là **private API** của Apple (không có header công khai) — có thể đổi ở bản macOS sau.
  Code đã kiểm tra trên macOS 27 (26A428).
- Giọng Siri phải được tải về trước; nếu chưa, API trả lỗi 422 kèm gợi ý giọng gần nhất.
- Server chỉ nên chạy local (`127.0.0.1`); đổi `--host` thì nên thêm lớp xác thực.
- Chỉ chạy được trên macOS (cần daemon Siri của hệ thống).

## Troubleshooting

| Lỗi | Cách xử lý |
|---|---|
| `voice '...' is not installed` | Mở System Settings → Siri → Voice để tải giọng, rồi `--list-voices` |
| `missing .../bin/siritts` | Chạy `make` |
| `mp3 encoding failed` | `brew install ffmpeg` (hoặc `lame`) |
| `Address already in use` | Đổi cổng: `--port 8791` hoặc `TTS_PORT=8791` |
| `cannot load SiriTTSService` | macOS quá cũ hoặc Siri chưa bật |
