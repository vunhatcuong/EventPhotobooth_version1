"""Build the kiosk into a fresh, writable Windows distribution directory."""
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def build():
    output = ROOT/'dist/EventPhotobooth'
    if any((output/path).exists() for path in ('license/license.key','sdk/M50II SDK','sdk/XT5 SDK')) or (output.exists() and any((output/'output').glob('*'))):
        raise FileExistsError('Build separately from a deployed kiosk.')
    if "PUBLIC_KEY = ''" in (ROOT/'core/license.py').read_text(encoding='utf8'):
        raise ValueError('Initialize the owner key before building')
    with tempfile.TemporaryDirectory() as work:
        subprocess.run([sys.executable,'-m','PyInstaller','--windowed','--onedir',
                        '--name','EventPhotobooth','--log-level','WARN',
                        '--workpath',work,'--specpath',work,'--distpath',str(Path(work)/'dist'),
                        '--hidden-import','PySide6.QtMultimedia',
                        '--hidden-import','PySide6.QtQuickControls2',
                        '--icon',str(ROOT/'config/icon.ico'),
                        '--hidden-import','win32timezone',
                        '--collect-submodules','uvicorn',
                        '--exclude-module','pytest','--exclude-module','imageio_ffmpeg',
                        str(ROOT/'main.py')],check=True,cwd=ROOT)
        shutil.copytree(Path(work)/'dist'/output.name,output,dirs_exist_ok=True)
    for directory in ('ui','theme/retro_theme','admin_web/static'):
        shutil.copytree(ROOT/directory,output/directory,dirs_exist_ok=True)
    for directory in ('templates','config','sdk/canon','sdk/fujifilm','license','output','logs'):
        (output/directory).mkdir(parents=True,exist_ok=True)
    for path in ('config/config.json','config/icon.ico','config/video_waiting.mp4','templates/template_001.png'):
        if not (output/path).exists():
            shutil.copy2(ROOT/path,output/path)


if __name__=='__main__':
    build()
