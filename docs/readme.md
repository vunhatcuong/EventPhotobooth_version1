# EventPhotobooth V2.0

Hướng dẫn vận hành và kiến trúc của EventPhotobooth. Xem [cài đặt trên Windows](setup.md) để chạy ứng dụng, cấp license và đóng gói.

## 1. Mục tiêu và phạm vi

Ứng dụng desktop Windows phục vụ photobooth tại sự kiện, hoạt động offline, hỗ trợ màn hình cảm ứng, remote, camera Canon/Fujifilm/webcam, tự động ghép ảnh vào frame PNG đục lỗ và in ảnh. Có Admin Web nội bộ và License Manager. Ưu tiên ổn định, giao diện mượt, cấu trúc đơn giản.

Không triển khai filter, QR, customer web, cloud, database hoặc công cụ tạo frame mới. Sử dụng tool đục lỗ hiện có bên ngoài dự án. Không tự bổ sung thanh toán khi chưa có yêu cầu xác nhận.

## 2. Kiến trúc

Modular Monolith + Controller/State Machine + Camera Process độc lập + Local Admin Web.

```mermaid
flowchart TD
    UI[QML UI] --> C[Controller]
    WEB[Admin Web] --> C
    C --> CORE[Core Modules]
    C --> HW[Hardware]
    HW --> CAM[Camera Process]
    HW --> PRINT[Printer Queue]
    CORE --> FS[Local Filesystem]
    CONFIG[config.json] --> C
    THEME[Theme Tokens] --> UI
```

```text
EventPhotobooth/
├── main.py
├── AGENTS.md
├── requirements.txt
├── .gitignore
├── config/
│   ├── config.json
│   ├── icon.ico
│   └── video_waiting.mp4
├── docs/
│   ├── readme.md
│   └── setup.md
├── core/
│   ├── __init__.py
│   ├── controller.py
│   ├── config.py
│   ├── session.py
│   ├── template.py
│   ├── image_processor.py
│   ├── storage.py
│   ├── license.py
│   └── utils.py
├── hardware/
│   ├── __init__.py
│   ├── camera/
│   │   ├── __init__.py
│   │   ├── camera.py
│   │   ├── webcam.py
│   │   ├── canon.py
│   │   ├── fujifilm.py
│   │   └── camera_process.py
│   └── printer.py
├── ui/
│   ├── Main.qml
│   ├── Welcome.qml
│   ├── TemplateSelection.qml
│   ├── Capture.qml
│   ├── Preview.qml
│   └── ThankYou.qml
├── theme/retro_theme/
│   ├── tokens.json
│   ├── qml/
│   └── assets/
│       ├── images/
│       ├── icons/
│       ├── fonts/
│       └── sounds/
├── admin_web/
│   ├── __init__.py
│   ├── server.py
│   └── static/
│       ├── index.html
│       ├── style.css
│       └── app.js
├── sdk/
│   ├── canon/
│   └── fujifilm/
├── templates/
│   ├── template_001.png
│   └── template_002.png
├── tools/
│   ├── license_generator.py
│   └── build.py
├── license/license.key
├── output/
├── logs/app.log
└── tests/
```

| Module | Trách nhiệm |
|---|---|
| main.py | Khởi động, shutdown, kiểm tra license, tạo controller và UI |
| controller.py | State machine, QML bridge, điều phối worker và lệnh admin |
| config.py | Đọc, validate, cập nhật config an toàn |
| session.py | Session ID, trạng thái, tiến độ, lịch sử in |
| template.py | Alpha channel, nhận diện slot, tọa độ và mask |
| image_processor.py | EXIF orientation, crop, resize, compose |
| storage.py | Lưu ảnh và session JSON, phục hồi dữ liệu |
| license.py | Xác minh chữ ký, máy, thời hạn |
| utils.py | Logging và tiện ích chung |
| hardware/camera/ | Interface camera, adapter từng hãng, IPC và recovery |
| printer.py | Khổ giấy, DPI, offset, queue, retry và reprint |
| ui/ | Hiển thị và animation; không chứa nghiệp vụ |
| admin_web/server.py | FastAPI, xác thực, API và static files |

## 3. Luồng hoạt động

```mermaid
flowchart TD
    A[Start] --> B[Load Config]
    B --> C{License valid?}
    C -->|No| D[Activation]
    D --> C
    C -->|Yes| E[Initialize Hardware and Admin Web]
    E --> W[Welcome]
    W -->|Idle 30s| V[Waiting Video Loop]
    V -->|Touch| W
    W -->|Start| S[Create Session and Select Template]
    S --> T[Detect PNG Slots]
    T --> L[Live View]
    L --> R[Touch or Remote Trigger]
    R --> N[Countdown and Capture]
    N --> Q{Capture valid?}
    Q -->|No| L
    Q -->|Yes| P[Save Original and Show Thumbnail]
    P --> K{Enough Photos?}
    K -->|No| L
    K -->|Yes| M[Auto Compose and Save Final]
    M --> F[Preview]
    F -->|Home| W
    F -->|Print| J[Persist Print Job]
    J -->|Simulated or submitted| Y[Thank You]
    J -->|Failed or uncertain| F
    Y --> W
```

- Idle video chỉ chạy tại Welcome, loop toàn màn hình, chạm để trở về Welcome. Không phát giữa phiên.
- Khách chủ động kích hoạt từng lần chụp; không tự chụp liên tiếp. Countdown mặc định 3 giây. Khóa trigger trong lúc đang xử lý.
- Số ảnh cần chụp bằng số slot hợp lệ. Chỉ tăng tiến độ sau khi nhận và lưu ảnh thành công.
- Khi đủ ảnh, ứng dụng tự ghép và lưu ảnh cuối. Chạm ảnh để phóng to, chọn **Print** để in hoặc **Home** để về trang đầu.
- Thank You xuất hiện khi in giả lập thành công hoặc Windows nhận lệnh. Nếu kết quả chưa rõ, nhân viên kiểm tra hàng đợi và máy in trước khi in lại.
- Timeout phiên, hủy phiên và lỗi thiết bị phải đưa ứng dụng về trạng thái an toàn; không tự gửi lệnh in.

## 4. Camera và remote

Camera interface thống nhất: connect, disconnect, start/stop live view, capture, status. Adapter webcam dùng để phát triển trước; Canon EDSDK và Fujifilm SDK tích hợp sau khi xác nhận phiên bản, DLL, kiến trúc 64-bit và quyền sử dụng SDK.

Camera process sở hữu SDK; main process gửi command và nhận event qua IPC. Live view dùng buffer giới hạn (ưu tiên frame mới nhất), ảnh chụp truyền qua đường dẫn hoặc dữ liệu có session/capture ID. Có timeout, heartbeat, reconnect và shutdown sạch. Không nhận ảnh muộn của phiên cũ vào phiên mới.

Touch và keyboard trigger đi qua controller. Remote RW-221 nối trực tiếp camera có thể kích hoạt màn trập ngay, không đảm bảo countdown hoặc khóa vật lý. Cần kiểm tra sự kiện nhận ảnh từ SDK; nếu cần countdown trước khi chụp, dùng remote phát tín hiệu về PC hoặc cơ chế tương thích đã có của SelfPhotobooth. Không gửi thêm lệnh capture khi camera đã chụp bằng remote.

## 5. Template PNG

Mỗi template là duy nhất một PNG RGBA đục lỗ sẵn. Không có template.json, background, overlay hay preview riêng. Tool đục lỗ hiện có được sử dụng độc lập.

1. Đọc alpha channel, tìm các vùng trong suốt liên thông, loại nhiễu theo ngưỡng cấu hình.
2. Kiểm tra slot tách biệt, không nối với viền ngoài, không có vùng trong suốt trang trí gây nhầm lẫn. Từ chối frame không hợp lệ.
3. Tạo bounding box và mask; sắp xếp theo hàng từ trên xuống, trong hàng từ trái sang phải (dung sai hàng cấu hình được).
4. Cache kết quả trong bộ nhớ; không tạo metadata trên đĩa.
5. Sửa hướng EXIF, crop kiểu cover, resize giữ tỷ lệ, áp mask và ghép ảnh theo thứ tự chụp.
6. Composite PNG frame lên trên, giữ biên alpha mượt, xuất JPEG chất lượng cao theo kích thước frame.

Kiểm thử frame 1–4 slot, bố cục ngang/dọc, lỗ không chữ nhật, alpha bán trong suốt, frame lỗi và ảnh khác tỷ lệ. Đối chiếu thuật toán với tool cũ trước khi chốt ngưỡng.

## 6. UI và theme

Giao diện PySide6/QML dùng `theme/retro_theme/`. Welcome phát video khi chờ. Chọn khung bằng cách vuốt hoặc bấm mũi tên. Camera hiển thị toàn màn hình cả khi đếm ngược, ảnh thu nhỏ nằm phía dưới. Preview hiển thị trọn ảnh ghép, không thêm viền trắng. Thank You tự quay về Welcome.

Theme tokens quản lý màu, font, kích thước, radius và animation. Các component dùng chung chỉ tách khi có nhu cầu tái sử dụng. Mục tiêu 60 FPS (cần đo trên thiết bị thật).

| Hiệu ứng | Mặc định đề xuất |
|---|---:|
| Screen fade/slide | 350 ms |
| Button scale | 120 ms |
| Template selection | 250 ms |
| Countdown zoom/fade | 1000 ms mỗi số |
| White flash | 150 ms |
| Thumbnail slide | 300 ms |
| Preview fade/scale | 600 ms |
| Thank You fade | 600 ms |
| Waiting video crossfade | 500 ms |

Camera chạy process riêng; compose và print chạy worker; Admin Web chạy background thread. Mọi cập nhật QML thực hiện trên UI thread qua Qt signals. Không sleep hoặc thực hiện I/O nặng trên UI thread.

## 7. Configuration

Dùng [config/config.json](../config/config.json) của bản đang chạy. Cấu hình dùng chung cho các sự kiện. Mặc định dùng webcam, phím Space, đếm ngược 3 giây, video chờ sau 30 giây, in giả lập và màn cảm ơn 5 giây. Giao diện đọc màu, font và hiệu ứng từ [tokens.json](../theme/retro_theme/tokens.json).

Khi cần chỉnh chỉ số camera, thời gian chờ thiết bị, DPI, độ lệch in, thuật toán nhận diện ô ảnh, đường dẫn, tài khoản hoặc nhật ký, hãy đóng ứng dụng, sửa cấu hình rồi mở lại. Xem [hướng dẫn quản trị](setup.md#administrator) để thay mật khẩu. Không chia sẻ tệp cấu hình chứa thông tin đăng nhập.

## 8. Storage và session

```text
output/{event_name}/
├── originals/
│   ├── 0001_01.jpg
│   └── 0001_02.jpg
├── final/
│   └── 0001.jpg
└── sessions/
    └── 0001.json
```

Số phiên tăng riêng theo từng sự kiện. Khi mở lại, ứng dụng lấy số lớn nhất còn trên đĩa trong ba thư mục rồi cộng một. Sau khi xóa hết, bộ đếm trong bộ nhớ tiếp tục tăng cho đến khi nạp lại sự kiện. Ví dụ bản ghi phiên rút gọn

```json
{
  "session_id": "0001",
  "template": "template_001.png",
  "created_at": "2026-12-25T16:30:00+07:00",
  "status": "completed",
  "originals": ["originals/0001_01.jpg", "originals/0001_02.jpg"],
  "final_image": "final/0001.jpg",
  "print_jobs": []
}
```

Lưu ảnh ngay khi nhận, cập nhật JSON atomic, dùng khóa khi nhiều thread ghi. Các phiên từng chụp lại có thể chứa tệp mang hậu tố như `_a2`. Khi restart, đánh dấu phiên dang dở và phục hồi lịch sử; không tự in lại job có trạng thái không xác định.

## 9. Printing

printer.py quản lý toàn bộ print queue, khổ giấy, DPI, copies, offset, retry và reprint. Mặc định A5 148 × 210 mm; kiểm tra driver Epson L8050 hỗ trợ khổ giấy, borderless và hiệu chỉnh lệch lề trên máy thật. Không kéo giãn ảnh.

```mermaid
flowchart TD
    A[Print Request] --> B[Persist Queued Job]
    B --> C[Print Worker]
    C -->|Mock| S[Simulated]
    C -->|Windows| D[Prepare Paper and Image]
    D --> E[Windows Spooler]
    E --> F{Result}
    F -->|Accepted| G[Submitted]
    F -->|Error| H[Failed]
    H -->|Admin Retry| B
    G --> I[Monitor if Supported]
```

Hàng đợi sử dụng `queued`, `submitting`, `simulated`, `submitted`, `failed` và `unknown`. Submitted không đồng nghĩa ảnh đã in vật lý. Chỉ đánh dấu confirmed nếu có bằng chứng phù hợp từ thiết bị hoặc nhân viên. Job có ID riêng; chống double-click; reprint tạo job mới. Không tự retry job unknown để tránh in trùng.

## 10. Admin Web

Sau khi kích hoạt, mở [Admin Web](http://127.0.0.1:8765/#settings) trên máy booth. Máy chủ chỉ hỗ trợ localhost. Phiên đăng nhập có hiệu lực 30 phút. Các lệnh ghi cần xác thực và mã CSRF.

### Chọn lại hoặc tạo sự kiện

1. Mở **Cài đặt → Sự kiện**, bấm vào ô **Tên sự kiện** để xem danh sách. Bấm **Làm mới** nếu vừa bổ sung thư mục sự kiện.
2. Gõ một phần tên, có thể bỏ dấu. Ví dụ `dam cuoi` tìm được `Đám cưới 01`. Bấm tên hoặc dùng ↑/↓ rồi Enter. Esc đóng gợi ý. Để tạo sự kiện, nhập tên mới, tối đa 100 ký tự gồm chữ, số, khoảng trắng, dấu gạch ngang hoặc gạch dưới.
3. Bấm **Lưu cấu hình** khi booth và hàng đợi in đã rảnh. **Bỏ thay đổi** khôi phục giá trị đang dùng. Kiểm tra tên ở thanh bên trước khi chụp.

Danh sách lấy từ các thư mục có tên hợp lệ, đủ `sessions/`, `originals/` và `final/` dưới `storage.output_directory`. Đổi tên trong ô này sẽ mở hoặc tạo sự kiện khác. Dữ liệu sự kiện cũ vẫn ở nguyên chỗ. Lịch sử phiên, ảnh, thống kê và lịch sử in theo sự kiện. Template, camera, máy in, video và giao diện dùng chung.

### Tùy chọn vận hành

Ngoài tên sự kiện, người vận hành chọn loại camera, đếm ngược, phím chụp, chế độ in, số bản in, thời gian phiên và video chờ. Tên máy in và khổ giấy chỉ hiện khi chọn máy in Windows. Phím chụp và thời gian chờ video chỉ hiện khi bật tính năng tương ứng.

### Xóa dữ liệu

**Thao tác này không thể hoàn tác.** Sao lưu thư mục sự kiện trước khi xóa. Lưu hoặc bỏ thay đổi đang sửa, đợi kết thúc phiên chụp và hàng đợi in, rồi mở **Cài đặt → Xóa dữ liệu**. Kiểm tra tên và số phiên, bấm **Xóa dữ liệu sự kiện** và nhập chính xác tên đang hiển thị. Nếu danh sách phiên thay đổi, hãy làm mới và kiểm tra lại.

Ứng dụng xóa bản ghi phiên, lịch sử in trong bản ghi, ảnh gốc và ảnh ghép đúng quy tắc đặt tên của các phiên đã nhận diện, kể cả các lần chụp lại. Thư mục sự kiện vẫn còn trong gợi ý. Các sự kiện khác, template, license, cấu hình, nhật ký và tệp ngoài phạm vi được giữ lại. Nếu có tệp bị khóa, một phần dữ liệu có thể đã bị xóa. Đóng tệp đang mở, làm mới và kiểm tra số phiên còn lại trước khi thử tiếp.

## 11. License Manager

Tái sử dụng cơ chế SelfPhotobooth nếu tương thích. Nếu phải triển khai mới, dùng license offline có chữ ký bất đối xứng, Machine ID, thời hạn hoặc lifetime và mã sản phẩm. Ứng dụng chỉ chứa public key; tools/license_generator.py và private key chỉ dành cho chủ sở hữu, không phân phối trong EXE. Kiểm tra license trước khi cho khách sử dụng. License lỗi hiển thị activation, không crash. Kiểm thử license sai máy, hết hạn, bị sửa và thiếu file. Cơ chế chống chỉnh đồng hồ offline có giới hạn, cần xác định chính sách riêng.

## 12. Công nghệ và cài đặt

Python 64-bit (đề xuất 3.11, xác nhận tương thích SDK), PySide6, Qt Multimedia, Pillow, OpenCV, FastAPI, Uvicorn, PyWin32, Cryptography, Pytest, PyInstaller. Pin phiên bản sau khi kiểm tra tương thích. SDK DLL lấy từ nhà cung cấp hoặc bộ tích hợp hợp lệ hiện có.

Chạy PowerShell tại thư mục dự án. Xem [kiểm thử tự động](setup.md#automated-checks) để chạy riêng nhóm test Admin Web.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m pytest tests -q
```

Xem [hướng dẫn build](setup.md#build) và chạy thử bản đóng gói trên máy đích trước sự kiện.

## 13. Kế hoạch triển khai

| Phase | Công việc | Điều kiện hoàn thành |
|---|---|---|
| 1 | Khởi tạo cấu trúc, config, logging, AGENTS.md | Config hợp lệ, lỗi được ghi log |
| 2 | QML, theme, navigation, idle video | Chạy đủ màn hình, transition mượt |
| 3 | Webcam và template PNG | Live view, nhận diện slot, ghép ảnh đúng |
| 4 | Session và storage | Luồng chụp đầy đủ, không trùng ID, lưu ảnh đúng |
| 5 | Canon/Fujifilm và remote | Capture thật, reconnect, không nhận nhầm ảnh |
| 6 | Printer và queue | In đúng khổ, offset, retry và phục hồi |
| 7 | Admin Web | Xác thực, lịch sử, in lại, config an toàn |
| 8 | License | Offline validation, activation, bảo vệ private key |
| 9 | Stability và build | Test thiết bị thật, đóng gói và chạy thử sự kiện |

Có thể dùng camera/printer giả lập trong quá trình phát triển; không được bypass license trong bản thương mại. Mỗi phase phải chạy được và có test trước khi chuyển phase.

## 14. Acceptance checklist

- [ ] Khởi động với license hợp lệ; từ chối license sai/hết hạn.
- [ ] Welcome phát video sau 30 giây; touch thoát video; không phát giữa phiên.
- [ ] Template PNG được nhận diện đúng số lượng và thứ tự slot.
- [ ] Touch/remote chụp đúng một ảnh mỗi lần; countdown đúng với trigger được phần mềm kiểm soát.
- [ ] Camera mất kết nối có thông báo và recovery, không làm crash UI.
- [ ] Ảnh gốc và final được lưu đúng, không méo hoặc ghép sai thứ tự.
- [ ] UI không đứng khi capture, compose hoặc print; đo FPS trên máy thật.
- [ ] Print queue không tạo job trùng; reprint và retry hoạt động.
- [ ] Restart không mất lịch sử hoặc tự in trùng job không rõ trạng thái.
- [ ] Admin Web từ chối truy cập trái phép và chặn đổi hoặc xóa sự kiện khi đang chụp hoặc còn lệnh in.
- [ ] Tìm không dấu, chọn lại sự kiện, kiểm tra ảnh và lịch sử sau khi chuyển qua lại.
- [ ] Dùng dữ liệu tạm để kiểm tra xác nhận xóa, phiên mới phát sinh và cách ly dữ liệu giữa các sự kiện.
- [ ] Chạy thử liên tục nhiều phiên và kiểm tra tài nguyên, log, dung lượng đĩa.
- [ ] EXE chạy trên máy Windows sạch, không chứa private key.

## 15. Quy tắc phát triển

Giữ nguyên cấu trúc đã thống nhất; không tự tạo thêm service, database, framework hoặc file không cần thiết. Không hardcode thông số vận hành. UI không xử lý nghiệp vụ. Không viết lại tool đục lỗ hiện có. Không thay đổi giao thức SDK hoặc license cũ khi chưa kiểm chứng. Ghi log lỗi nhưng không ghi secrets. Không commit license thật, private key, output ảnh khách, logs hoặc SDK không được phép phân phối. Cập nhật tài liệu khi thay đổi hành vi.

## 16. Điểm cần xác nhận trước khi release

- Source SelfPhotobooth cũ chưa được đối chiếu: cần kiểm tra camera adapter, remote, license và thuật toán frame.
- Remote trực tiếp camera có hỗ trợ countdown hay không; xác nhận trên thiết bị thật.
- Khả năng xác nhận in vật lý từ driver Epson; hiệu chỉnh khổ A5 và offset.
- Thống nhất thời gian lưu ảnh, lịch sao lưu và người được phép xóa dữ liệu.
- Thanh toán không nằm trong workflow baseline hiện tại; chỉ bổ sung nếu được yêu cầu.
