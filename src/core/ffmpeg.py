import os
import sys
import shutil
from typing import Optional
from src.config import BASE_DIR

def find_ffmpeg_dir() -> Optional[str]:
    """설정된 커스텀 경로, 시스템 PATH, bin 폴더, PyInstaller 임시 폴더에서 ffmpeg 탐색"""
    from src.core.settings import SettingsManager
    custom_dir = SettingsManager.get_instance().get('custom_ffmpeg', '').strip()
    if custom_dir and os.path.isdir(custom_dir):
        if os.path.isfile(os.path.join(custom_dir, 'ffmpeg.exe')):
            return custom_dir

    temp_dir = getattr(sys, '_MEIPASS', '') if getattr(sys, 'frozen', False) else ''

    candidate_dirs = [
        os.path.join(BASE_DIR, 'bin'),
        BASE_DIR,
        os.path.join(temp_dir, 'bin') if temp_dir else '',
        temp_dir,
    ]

    for cdir in candidate_dirs:
        if cdir and os.path.isdir(cdir):
            ffmpeg_path = os.path.join(cdir, 'ffmpeg.exe')
            if os.path.isfile(ffmpeg_path):
                return cdir

    sys_ffmpeg = shutil.which('ffmpeg')
    if sys_ffmpeg:
        return os.path.dirname(sys_ffmpeg)

    try:
        import imageio_ffmpeg
        img_ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        if img_ffmpeg and os.path.isfile(img_ffmpeg):
            bin_dir = os.path.join(BASE_DIR, 'bin')
            target_bin = os.path.join(bin_dir, 'ffmpeg.exe')
            if not os.path.isfile(target_bin):
                try:
                    os.makedirs(bin_dir, exist_ok=True)
                    shutil.copy2(img_ffmpeg, target_bin)
                    return bin_dir
                except Exception:
                    pass
            return bin_dir if os.path.isfile(target_bin) else img_ffmpeg
    except Exception:
        pass

    return None

