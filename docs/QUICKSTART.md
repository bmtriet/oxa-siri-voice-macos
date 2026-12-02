# Quickstart — start app & generate audio với curl

Tài liệu ngắn để chạy API Siri TTS và tạo file mp3 bằng `curl`.
Chi tiết kiến trúc xem [README](../README.md).

## 1. Cài đặt (một lần)

```bash
brew install opus ffmpeg        # giải mã Opus + encode mp3
make                            # build bin/siritts
```

Giọng Siri phải có sẵn: **System Settings → Apple Intelligence & Siri → Voice**.
Kiểm tra:

```bash
./bin/siritts --list-voices
```

Cần bật/tải thêm voice? Mở **System Settings → Apple Intelligence & Siri → Voice**, hoặc xem
hướng dẫn có ảnh tại **http://127.0.0.1:8790/guide** (ảnh cũng nằm trong `docs/img/`).

```
default: vi-VN-u-sd-vnct / vi-VN-C
vi-VN-A    vi-VN               # Siri Voice 1
vi-VN-B    vi-VN               # Siri Voice 2
vi-VN-C    vi-VN-u-sd-vnct     # Siri Voice 3
vi-VN-D    vi-VN-u-sd-vnct     # Siri Voice 4
Simone     en-US
```

## 2. Start app

Cách nhanh (chạy nền + mở UI):

```bash
./start.sh                  # build nếu cần, chạy nền, mở http://127.0.0.1:8790/
./start.sh status           # xem trạng thái + health
./start.sh stop             # dừng
TTS_NO_OPEN=1 ./start.sh    # không tự mở browser
```

Hoặc double-click **`Siri TTS.command`** trong Finder (macOS). Quản lý chi tiết hơn:

```bash
./scripts/tts.sh start|stop|restart|status
```

Hoặc chạy foreground:

```bash
make run                                  # http://127.0.0.1:8790
python3 server/app.py --port 8791         # đổi cổng
TTS_PORT=8791 ./scripts/tts.sh start      # đổi cổng qua env
```

Mở UI test: **http://127.0.0.1:8790/**

Kiểm tra API sống:

```bash
curl -s http://127.0.0.1:8790/health
# {"ok": true, "binary": ".../bin/siritts", "voices": 5, "defaultVoice": {...}}
```

## 3. Gen audio bằng curl

### 3.1. mp3 cơ bản (giọng Siri mặc định)

```bash
curl -X POST http://127.0.0.1:8790/api/tts \
  -H 'Content-Type: application/json' \
  -d '{"text":"Xin chào, đây là bản tin thử nghiệm."}' \
  -o out.mp3
```

### 3.2. Chọn giọng

`voice` nhận nhãn `Siri Voice N`, mã voice (`vi-VN-B`) hoặc `Linh`:

```bash
# Siri Voice 2 (nam)
curl -X POST http://127.0.0.1:8790/api/tts \
  -H 'Content-Type: application/json' \
  -d '{"text":"Đây là giọng Siri số hai.","voice":"Siri Voice 2"}' -o voice2.mp3

# Siri Voice 4 (nam, Cần Thơ) — gửi kèm lang cho chắc
curl -X POST http://127.0.0.1:8790/api/tts \
  -H 'Content-Type: application/json' \
  -d '{"text":"Đây là giọng Siri số bốn.","voice":"vi-VN-D","lang":"vi-VN-u-sd-vnct"}' -o voice4.mp3
```

### 3.3. Đầy đủ tham số

```bash
curl -X POST http://127.0.0.1:8790/api/tts \
  -H 'Content-Type: application/json' \
  -d '{
        "text": "Chào buổi sáng, hôm nay trời đẹp.",
        "voice": "Siri Voice 3",
        "speed": 1.5,
        "pitch": 1.0,
        "volume": 0.9
      }' \
  -o sang.mp3
```

| Tham số | Kiểu | Mặc định | Ghi chú |
|---|---|---|---|
| `text` | string | — | bắt buộc, tối đa 5000 ký tự |
| `voice` | string | giọng Siri đang chọn | `Siri Voice 1..4`, `vi-VN-A..D`, `Linh` |
| `lang` | string | theo voice / cài đặt Siri | `vi-VN`, `vi-VN-u-sd-vnct`, `en-US` |
| `speed` | number | `1.0` | **0.25–4.0**, giữ nguyên cao độ (atempo) |
| `rate` | number | — | *deprecated* — alias cũ của `speed` |
| `pitch` | number | `1.0` | ~0.5–2.0 |
| `volume` | number | `1.0` | 0–1 |

### 3.4. Xem metadata / đặt tên file tải về

```bash
# Header trả về: X-Voice, X-Duration, X-Audio-Id, X-Chars
curl -D - -o out.mp3 -X POST http://127.0.0.1:8790/api/tts \
  -H 'Content-Type: application/json' \
  -d '{"text":"Kiểm tra header.","speed":1.5}'

# Header gồm: X-Voice, X-Duration (sau khi đổi tốc độ), X-Audio-Id, X-Chars, X-Speed
# Content-Disposition: attachment; filename="ban-tin.mp3"
curl -OJ -X POST 'http://127.0.0.1:8790/api/tts?download=ban-tin.mp3' \
  -H 'Content-Type: application/json' \
  -d '{"text":"Bản tin buổi sáng."}'
```

### 3.5. Lấy URL thay vì file (JSON)

```bash
curl -s -X POST http://127.0.0.1:8790/api/tts/url \
  -H 'Content-Type: application/json' \
  -d '{"text":"Kiểm tra endpoint URL.","speed":1.2}'
```

```json
{"ok":true,"voice":"vi-VN-C","language":"vi-VN-u-sd-vnct","duration":1.57,
 "id":"e536f456...","url":"/audio/e536f456....mp3","file":"/.../.audio/e536f456....mp3"}
```

Tải lại file đã tạo (hỗ trợ `Range`):

```bash
curl -o lai.mp3 http://127.0.0.1:8790/audio/e536f456....mp3
curl -r 0-9999 -o doan-dau.mp3 http://127.0.0.1:8790/audio/e536f456....mp3
```

### 3.6. Phát trên loa máy / dừng

```bash
curl -s -X POST http://127.0.0.1:8790/api/speak \
  -H 'Content-Type: application/json' \
  -d '{"text":"Đang phát thử nghiệm.","voice":"Siri Voice 1","volume":0.6}'

curl -s -X POST http://127.0.0.1:8790/api/stop
```

### 3.7. Text dài từ file

```bash
# jq: đọc cả file thành 1 string rồi bọc JSON
jq -Rs '{text: .}' bai-viet.txt \
  | curl -X POST http://127.0.0.1:8790/api/tts \
      -H 'Content-Type: application/json' --data-binary @- -o bai-viet.mp3

# không có jq
python3 -c 'import json,sys; print(json.dumps({"text": open(sys.argv[1]).read()}))' bai-viet.txt > /tmp/body.json
curl -X POST http://127.0.0.1:8790/api/tts \
  -H 'Content-Type: application/json' -d @/tmp/body.json -o bai-viet.mp3
```

### 3.8. WAV thay vì mp3 (CLI, không qua API)

```bash
./bin/siritts --text "Xin chào" --format wav --out out.wav
./bin/siritts --text-file bai-viet.txt --voice "Siri Voice 2" --format wav --out bai.wav
```

## 4. API

| Method | Endpoint | Kết quả |
|---|---|---|
| GET | `/` | UI test |
| GET | `/guide` | hướng dẫn bật thêm voice (kèm ảnh) |
| GET | `/docs` | tài liệu API (người + agent) |
| GET | `/openapi.json` | OpenAPI 3.1 |
| GET | `/llms.txt` | tóm tắt API cho LLM |
| GET | `/health` | trạng thái, số voice, voice mặc định |
| GET | `/voices` | voice đã tải + nhãn `Siri Voice N` |
| POST | `/api/tts` | `audio/mpeg` (mp3) |
| POST | `/api/tts/url` | JSON kèm URL mp3 |
| POST | `/api/speak` | tạo mp3 + phát qua loa |
| POST | `/api/stop` | dừng phát |
| GET | `/audio/<id>.mp3` | tải/phát file (Range OK) |

Mã lỗi: `400` JSON sai, `422` không tổng hợp được (voice chưa tải, text rỗng…),
`404` không có endpoint/file, `405` sai method, `504` timeout.

```bash
# xem lỗi rõ ràng
curl -s -X POST http://127.0.0.1:8790/api/tts \
  -H 'Content-Type: application/json' \
  -d '{"text":"abc","voice":"Khong Co"}'
# {"ok": false, "error": "siritts: voice 'Khong Co' is not installed (closest: Linh / vi-VN-u-sd-vnct)..."}
```

## 5. Cho agent điều khiển

Agent có thể tự khám phá API qua:

```bash
curl -s http://127.0.0.1:8790/openapi.json     # OpenAPI 3.1
curl -s http://127.0.0.1:8790/llms.txt         # tóm tắt text cho LLM
open http://127.0.0.1:8790/docs                # bản HTML có ví dụ + schema tool
```

Luồng gợi ý: `GET /voices` (lấy `name` + `language`) → `POST /api/tts` hoặc
`POST /api/tts/url`; chọn giọng bằng nhãn `Siri Voice N`. Server tự lọc `/`, request
được xử lý tuần tự và lỗi trả `422` kèm `error`.

## 6. Lọc ký tự `/`

Server/CLI tự bỏ `/` (và `／ ⁄ ∕`) trước khi đọc, vì Siri phát âm thành "slash".
Ví dụ `Mở /Users/ban/báo cáo.pdf` → `Mở Users ban báo cáo.pdf`.

Muốn giữ nguyên thì dùng CLI: `./bin/siritts --text "a/b" --keep-slashes ...`.
API không có cờ này (luôn lọc).

## 7. Dừng app

```bash
./scripts/tts.sh stop
# hoặc
lsof -ti:8790 | xargs kill
```

## 8. Sự cố thường gặp

| Triệu chứng | Cách xử lý |
|---|---|
| `Address already in use` | `./scripts/tts.sh status` xem ai giữ cổng, hoặc đổi `TTS_PORT` |
| `voice '...' is not installed` | Tải giọng trong System Settings → Siri → Voice, rồi `./bin/siritts --list-voices` |
| `mp3 encoding failed` | `brew install ffmpeg` (hoặc `lame`) |
| `missing .../bin/siritts` | Chạy `make` |
| `cannot load SiriTTSService` | macOS quá cũ hoặc Siri chưa bật |
| Không nghe thấy khi `/api/speak` | Kiểm tra âm lượng hệ thống / output device; thử `afplay out.mp3` |
