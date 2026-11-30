"""Screenshot guide for enabling extra Siri voices (/guide)."""

GUIDE_HTML = """<!doctype html>
<html lang="vi">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hướng dẫn bật thêm giọng Siri</title>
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
         font:15px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; }
  .wrap { max-width:880px; margin:0 auto; padding:36px 20px 80px; }
  header { display:flex; align-items:center; gap:12px; margin-bottom:6px; }
  h1 { font-size:22px; margin:0; letter-spacing:-.2px; }
  .nav { margin-left:auto; display:flex; gap:8px; flex-wrap:wrap; }
  .nav a { color:var(--muted); text-decoration:none; font-size:13px; padding:6px 10px;
           border:1px solid var(--line); border-radius:999px; background:var(--panel); }
  .nav a:hover { color:var(--text); border-color:var(--accent); }
  .sub { color:var(--muted); margin:0 0 22px; }
  .os { display:flex; gap:12px; align-items:flex-start; background:var(--panel);
        border:1px solid var(--line); border-left:3px solid var(--accent);
        border-radius:10px; padding:12px 16px; margin:0 0 12px; }
  .os strong { white-space:nowrap; }
  .os p { margin:0; color:var(--muted); }
  .os .emoji { font-size:18px; line-height:1.4; }
  h2 { font-size:16px; margin:34px 0 12px; display:flex; align-items:center; gap:10px; }
  .step { width:26px; height:26px; border-radius:50%; background:var(--accent); color:#fff;
          font-size:13px; display:inline-flex; align-items:center; justify-content:center; flex:none; }
  p { margin:8px 0; }
  code { font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:13px;
         background:var(--panel-2); border:1px solid var(--line); border-radius:5px; padding:1px 5px; }
  pre { background:var(--panel-2); border:1px solid var(--line); border-radius:12px;
        padding:13px 16px; overflow:auto; margin:10px 0; }
  pre code { background:none; border:0; padding:0; font-size:12.5px; line-height:1.55; }
  figure { margin:12px 0 6px; }
  figure img { width:100%; height:auto; display:block; border-radius:12px;
               border:1px solid var(--line); box-shadow:0 12px 32px rgba(0,0,0,.22); }
  figcaption { color:var(--muted); font-size:12.5px; margin-top:8px; }
  table { width:100%; border-collapse:collapse; margin:12px 0; font-size:14px; }
  th, td { text-align:left; padding:9px 10px; border-bottom:1px solid var(--line); vertical-align:top; }
  th { color:var(--muted); font-weight:600; font-size:12px; text-transform:uppercase; letter-spacing:.05em; }
  .tip { color:var(--muted); border-left:3px solid var(--line); padding:4px 14px; margin:12px 0; }
  a { color:var(--accent); }
  .pill { display:inline-block; font-size:12px; border:1px solid var(--line); border-radius:999px;
          padding:3px 9px; color:var(--muted); }
</style>
<div class="wrap">
  <header>
    <h1>Bật thêm giọng Siri</h1>
    <nav class="nav">
      <a href="/">← UI test</a>
      <a href="/docs">API docs</a>
      <a href="/openapi.json">openapi.json</a>
    </nav>
  </header>
  <p class="sub">Tải đủ Siri Voice 1–4 trong System Settings, sau đó quay lại app để dùng.</p>

  <div class="os">
    <span class="emoji">🍎</span>
    <p><strong>Chỉ chạy trên macOS.</strong> App gọi daemon <code>SiriTTSService</code> của Apple nên
    không có bản Windows/Linux. Bạn dùng Windows vui lòng tìm repo khác nhé :D</p>
  </div>

  <h2><span class="step">1</span> Mở phần Voice trong System Settings</h2>
  <p><strong>System Settings → Apple Intelligence &amp; Siri → Voice</strong>
  (macOS cũ hơn: <strong>System Settings → Siri &amp; Spotlight → Siri Voice</strong>).</p>
  <p>Chọn ngôn ngữ <strong>Tiếng Việt</strong> (hoặc ngôn ngữ bạn muốn), rồi bấm vào từng voice để tải.</p>
  <figure>
    <img src="/guide/img/siri-voice-list.png"
         alt="Danh sách giọng trong System Settings: Linh (Enhanced), Siri Voice 1, Siri Voice 2, Vietnamese (Can Tho) Siri Voice 3 và Voice 4">
    <figcaption>Biểu tượng ☁︎ = chưa tải (bấm để tải, ví dụ Linh Enhanced 122,3 MB);
    “Using 59,8 MB” = đã tải. Voice 3/4 nằm dưới nhóm <em>Vietnamese (Can Tho, Vietnam)</em> —
    đây vẫn là tiếng Việt và app tự nhận đúng.</figcaption>
  </figure>

  <h2><span class="step">2</span> Nghe thử và chọn giọng đang dùng</h2>
  <p>Bấm nút ▶ cạnh mỗi voice để nghe mẫu. Voice có dấu ✓ là giọng Siri đang dùng; các voice
  còn lại vẫn dùng được qua app dù không phải giọng mặc định.</p>
  <figure>
    <img src="/guide/img/siri-voice-detail.png"
         alt="Bảng Voice, Rate, Pitch, Speech Volume của tiếng Việt với Siri Voice 2 và nút Reset Voice Settings">
    <figcaption>Tuỳ chỉnh Rate / Pitch / Speech Volume tại đây là mức mặc định của Siri;
    app có thanh Rate/Pitch/Volume riêng cho từng lần đọc nên không cần chỉnh ở đây.</figcaption>
  </figure>

  <h2><span class="step">3</span> Kiểm tra app đã thấy voice</h2>
  <p>Tải xong, chạy lại lệnh liệt kê (không cần restart server):</p>
  <pre><code>./bin/siritts --list-voices</code></pre>
  <pre><code>default: vi-VN-u-sd-vnct / vi-VN-C
vi-VN-A    vi-VN               # Siri Voice 1
vi-VN-B    vi-VN               # Siri Voice 2
vi-VN-C    vi-VN-u-sd-vnct     # Siri Voice 3
vi-VN-D    vi-VN-u-sd-vnct     # Siri Voice 4</code></pre>
  <p class="tip">Voice chưa hiện? Chờ vài giây cho macOS tải xong, kiểm tra dung lượng đã tăng
  trong System Settings, rồi chạy lại lệnh trên. Nếu vẫn thiếu, tắt/mở lại app Siri một lần.</p>

  <h2><span class="step">4</span> Dùng trong app</h2>
  <p>Mở <a href="/">UI test</a> (hoặc reload trang), chọn giọng trong dropdown — nhãn
  <span class="pill">Siri Voice 1…4</span> xuất hiện cùng mã voice. Cuối trang có nút
  <strong>Nghe thử</strong> cho từng giọng. Qua API:</p>
  <pre><code>curl -X POST http://127.0.0.1:8790/api/tts \\
  -H 'Content-Type: application/json' \\
  -d '{"text":"Xin chào, đây là giọng Siri số hai.","voice":"Siri Voice 2"}' \\
  -o voice2.mp3</code></pre>

  <h2>Sự cố thường gặp</h2>
  <table>
    <tr><th>Hiện tượng</th><th>Cách xử lý</th></tr>
    <tr><td>Không thấy voice mới trong app</td><td>Reload trang; chạy <code>./bin/siritts --list-voices</code>; đợi macOS tải xong</td></tr>
    <tr><td><code>voice '...' is not installed</code></td><td>Voice chưa tải hoặc gõ sai mã — dùng nhãn <code>Siri Voice N</code> hoặc lấy tên từ <code>/voices</code></td></tr>
    <tr><td>Không có mục Voice</td><td>Bật Siri trước (Apple Intelligence &amp; Siri), sau đó mới chọn ngôn ngữ/voice</td></tr>
    <tr><td>Voice 3/4 không nằm cùng nhóm</td><td>Chúng ở nhóm <em>Vietnamese (Can Tho, Vietnam)</em>; app vẫn nhận, không cần làm gì</td></tr>
    <tr><td>Windows</td><td>Repo này chỉ dùng được trên macOS 😄</td></tr>
  </table>

  <p style="margin-top:28px"><a href="/">UI test</a> ·
     <a href="/docs">API docs</a> ·
     <a href="/llms.txt">llms.txt</a></p>
</div>
</html>
"""
