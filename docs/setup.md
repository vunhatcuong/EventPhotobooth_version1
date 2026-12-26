# EventPhotobooth on Windows

Use 64-bit Python 3.11 and run these commands in the project directory.

```powershell
if (!(Test-Path config/config.json)) { Copy-Item config/config.example.json config/config.json }
if (!(Test-Path core/license.py)) { Copy-Item core/license.example.py core/license.py }
py -3.11 -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
& $python -m pytest tests -q
& $python main.py
```

The repository template has an empty verification key and rejects all licenses. For deployment, obtain the pinned `core/license.py` privately from the owner. Keep that module, the owner-only generator and issued licenses outside Git.

The application opens Activation until it verifies the configured key. Click the read-only Machine ID to copy its value with Ctrl+A and Ctrl+C. Activation reads the key from disk when you click Check license. It uses the Windows SMBIOS UUID and the UTC calendar date. Offline validation cannot guarantee an accurate local clock.

## License owner only

The public verification key is pinned in core/license.py. This project already has an initialized signer. The private key is protected by Windows DPAPI in %LOCALAPPDATA%\EventPhotoboothOwner\signing.dpapi. Protect the original Windows account and its recovery material. A copy of this file alone will not enable signing on another machine. Do not distribute this directory, the generator, the source tree or the owner account. Use --init only for an uninitialized product before its first build. Never replace a production key to resolve an activation problem.

To issue a license for an authorized machine, replace both example arguments. The output must be a new file.

```powershell
& $python tools/license_generator.py --machine '<UUID>' --expires '<YYYY-MM-DD>' --out .\issued.key
```

The expiry date is inclusive. Use lifetime only for a perpetual grant. Transfer the issued file to the target kiosk as license/license.key. SelfPhotobooth licenses have a different product ID.

## Administrator

Set admin.username and admin.password in the config/config.json next to the running app. Both default to admin. Change this default before an event. To reset the password, close the app, replace the entire scrypt$... value with the new password, save and launch again. Startup hashes the password and writes the configuration atomically. The dashboard omits this field. The source and packaged app have separate configurations.

After activation open http://127.0.0.1:8765 on the same computer. Sessions expire after 30 minutes. Refresh history before reprinting. Review the Windows queue and paper output before handling an unknown job. Submitted means the spooler accepted the job. Switch events only when the kiosk and print queue are idle. Restart after changes to server or log settings.

### Select or create an event

1. Open [Cài đặt](http://127.0.0.1:8765/#settings) and expand **Sự kiện**. Click **Tên sự kiện** to see saved names. Type part of a name with or without Vietnamese accents. Click a result or use the arrow keys and Enter. Escape dismisses suggestions.
2. Enter a new name to create a separate event. Click **Lưu cấu hình** when the booth and printer queue are idle. Confirm the event name in the sidebar. **Bỏ thay đổi** discards unsaved edits.
3. Use **Làm mới** to reload the list. If an event is missing, check the running application's `storage.output_directory`. Each event folder needs `sessions`, `originals` and `final` subdirectories. Source and packaged installations use separate data directories by default.

### Clear an event

Back up the event folder first. In **Cài đặt → Xóa dữ liệu**, verify the saved name and session count. Click **Xóa dữ liệu sự kiện** and type the exact name. This permanently removes recognized session records, print history and matching original and composed photos, including earlier attempts. The event folder remains available for reuse. Other events, shared settings, templates, license and logs are preserved.

If the session list changed, refresh and review the count again. If a file was locked, some deletions may have completed. Close open files and check the remaining sessions before retrying.

## Media and hardware

- Replace the supplied silent waiting loop in config/video_waiting.mp4 with the event video if desired. It plays only on an idle Welcome screen.
- Place one RGBA PNG per template in templates. The application detects openings from transparency using the configured thresholds. Each opening requires one shot. Check that decorative transparent elements do not form extra openings. No sidecar is used.
- With printing.mode set to mock, jobs are recorded as simulated without contacting the spooler. To print on paper set printing.mode to windows and restart. Set printing.printer_name to the exact queue returned by Get-Printer. Validate A5 size, offset, borderless support and print quality on paper before use.
- Webcam is the default. For canon or fujifilm, install one authorized matching 64-bit EDSDK.dll or XAPI.dll with its vendor dependencies under sdk. Validate USB mode, live view, JPEG capture and reconnection on the actual body. The configured keyboard key triggers the PC countdown. Direct RF shutters require separate hardware verification.
- Session timeout measures inactivity between actions. Preview offers Print and Home. Tap the photo to enlarge it. Protect the output directory using Windows permissions.

## Automated checks

Run from the source directory in PowerShell. The first command targets the admin API, event isolation, cleanup and browser suggestions. The second runs the full suite.

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
& .\.venv\Scripts\python.exe -m pytest tests -q -k "admin or event_selection or event_suggestions"
& .\.venv\Scripts\python.exe -m pytest tests -q
Remove-Item Env:QT_QPA_PLATFORM
```

The browser test uses the Qt WebEngine bundled with PySide6. Tests use temporary event data and simulated devices. Check the physical camera, printer, touch display and packaged app separately.

## Build

Run `& $python tools/build.py`. Deploy only dist/EventPhotobooth to a writable location. Keep the entire _internal folder. The build excludes the signing key, license, SDK binaries, history and logs. Existing distribution config and sample media are preserved when rebuilding. Use a fresh build directory for release. Never build into a live kiosk. Run activation, camera, printing, recovery and display checks on the target hardware before a commercial event.
