import os
import re
import threading
import traceback
from typing import Optional, Dict, Any, List

import yt_dlp
from yt_dlp.postprocessor.common import PostProcessor
from PyQt5.QtCore import QThread, pyqtSignal

from src.core.settings import SettingsManager
from src.core.logger import log_msg
from src.core.tagger import AudioTagManager
from src.core.image_utils import fetch_url_bytes, process_image_to_jpeg_bytes

class CustomAudioTagger(PostProcessor):
    def __init__(self, ydl=None, crop_square: bool = True, output_format: str = 'm4a',
                 cover_max_size: int = 600, id3_version: str = '2.3', logger=None, on_success=None):
        super().__init__(ydl)
        self.crop_square = crop_square
        self.output_format = output_format.lower()
        self.cover_max_size = cover_max_size
        self.id3_version = str(id3_version).strip()
        self.logger = logger
        self.on_success = on_success

    def log(self, msg: str, level: str = 'INFO'):
        log_msg(f"[Tagger] {msg}", level)
        if self.logger:
            self.logger(msg, level)
        else:
            print(f"[{level}] {msg}")

    def run(self, info: Dict[str, Any]):
        filepath = info.get('filepath')
        if not filepath or not os.path.isfile(filepath):
            alt_path = info.get('_filename')
            if alt_path:
                base, _ = os.path.splitext(alt_path)
                target = f"{base}.{self.output_format}"
                if os.path.isfile(target):
                    filepath = target

        if not filepath or not os.path.isfile(filepath):
            self.log(f"임베딩 대상 파일을 찾을 수 없습니다: {info.get('title')}", "WARNING")
            return [], info

        title = info.get('track') or info.get('title') or 'Unknown Title'
        artist = (
            info.get('artist') or
            info.get('creator') or
            info.get('uploader') or
            info.get('channel') or
            'Unknown Artist'
        )

        playlist_title = info.get('playlist_title') or info.get('playlist')
        if playlist_title and str(playlist_title).strip() and str(playlist_title).lower() != 'none':
            album = str(playlist_title).strip()
        elif info.get('album'):
            album = str(info.get('album')).strip()
        else:
            album = title

        raw_date = str(info.get('release_year') or info.get('release_date') or info.get('upload_date') or '')
        year_match = re.search(r'(19\d{2}|20\d{2})', raw_date)
        year = year_match.group(1) if year_match else ''

        thumb_url = info.get('thumbnail')
        if not thumb_url and info.get('thumbnails'):
            thumb_url = info['thumbnails'][-1].get('url')

        jpeg_bytes = None
        if self.cover_max_size != -1 and thumb_url:
            self.log(f"앨범 커버 다운로드 및 크롭 처리 중...", "INFO")
            raw_thumb = fetch_url_bytes(thumb_url)
            if raw_thumb:
                jpeg_bytes = process_image_to_jpeg_bytes(
                    raw_thumb,
                    crop_square=self.crop_square,
                    max_size=self.cover_max_size
                )
        elif self.cover_max_size == -1:
            self.log("기기 최적화: 앨범 커버 제외 (하드웨어 버퍼 보호)", "INFO")

        tags = {
            'title': title,
            'artist': artist,
            'album': album,
            'year': year,
            'genre': '',
            'track_number': ''
        }

        success = AudioTagManager.write_tags(filepath, tags, jpeg_bytes, id3_version=self.id3_version)
        if success:
            self.log(f"메타데이터 및 커버 임베딩 완료: {os.path.basename(filepath)}", "SUCCESS")
            if self.on_success:
                try:
                    self.on_success(filepath)
                except Exception:
                    pass
        else:
            self.log(f"태그 임베딩 실패: {os.path.basename(filepath)}", "WARNING")

        base_no_ext, _ = os.path.splitext(filepath)
        for junk_ext in ['.jpg', '.jpeg', '.png', '.webp']:
            junk_file = base_no_ext + junk_ext
            if os.path.isfile(junk_file):
                try:
                    os.remove(junk_file)
                except Exception:
                    pass

        return [], info


class DownloadWorker(QThread):
    total_progress_changed = pyqtSignal(int, str)  # 전체 진행률 (퍼센트, "3/10 곡 (30%)")
    track_progress_changed = pyqtSignal(int, str)  # 개별 곡 진행률 (퍼센트, 속도/남은시간)
    status_changed = pyqtSignal(str)              # 현재 곡 제목
    log_message = pyqtSignal(str, str)             # 로그 메시지
    finished_summary = pyqtSignal(dict)            # 완료 요약
    duplicate_prompt_requested = pyqtSignal(str, object, object)  # (파일명, response_dict, threading_event)

    def __init__(self, urls: List[str], save_dir: str, output_format: str,
                 crop_square: bool, ffmpeg_dir: str):
        super().__init__()
        self.urls = urls
        self.save_dir = save_dir
        self.output_format = output_format.lower()
        self.crop_square = crop_square
        self.ffmpeg_dir = ffmpeg_dir
        self.settings = SettingsManager.get_instance()
        self.is_cancelled = False
        self.session_duplicate_action: Optional[str] = None

    def cancel(self):
        self.is_cancelled = True

    def run(self):
        try:
            self._do_run()
        except Exception as e:
            err_tb = traceback.format_exc()
            log_msg(f"DownloadWorker execution error:\n{err_tb}", "ERROR")
            self.log_message.emit(f"작업 오류: {e}", "ERROR")
            self.finished_summary.emit({
                'total_urls': len(self.urls),
                'success': 0,
                'failed': len(self.urls),
                'skipped': 0,
            })

    def _do_run(self):
        total_urls = len(self.urls)
        summary = {
            'total_urls': total_urls,
            'success': 0,
            'failed': 0,
            'skipped': 0,
        }

        os.makedirs(self.save_dir, exist_ok=True)

        def on_track_success(path: str):
            summary['success'] += 1

        for url_idx, url in enumerate(self.urls, 1):
            if self.is_cancelled:
                self.log_message.emit("사용자에 의해 다운로드가 중단되었습니다.", "WARNING")
                break

            base_pct = int(((url_idx - 1) / total_urls) * 100)
            self.total_progress_changed.emit(base_pct, f"{url_idx - 1} / {total_urls} 곡 ({base_pct}%)")
            self.status_changed.emit(f"분석 중: {url}")
            self.log_message.emit(f"\n--- URL 처리 시작 ({url_idx}/{total_urls}): {url} ---", "INFO")

            def ydl_progress_hook(d):
                if self.is_cancelled:
                    raise Exception("DOWNLOAD_CANCELLED")

                status = d.get('status')
                if status == 'downloading':
                    total_bytes = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
                    downloaded = d.get('downloaded_bytes') or 0
                    speed = d.get('speed') or 0
                    eta = d.get('eta') or 0

                    track_percent = int((downloaded / total_bytes * 100)) if total_bytes > 0 else 0
                    speed_str = f"{speed / 1024 / 1024:.2f} MB/s" if speed else "N/A"
                    eta_str = f"{int(eta)}초" if eta else "계산 중"

                    filename = os.path.basename(d.get('filename', ''))
                    self.status_changed.emit(f"다운로드 중: {filename}")
                    self.track_progress_changed.emit(track_percent, f"{track_percent}% ({speed_str}, 남은 시간: {eta_str})")

                    # 플레이리스트 여부 확인
                    pl_idx = d.get('playlist_index') or d.get('playlist_autonumber')
                    pl_count = d.get('playlist_count') or d.get('n_entries')

                    if pl_count and pl_count > 1:
                        overall_pct = int(((pl_idx - 1 + (track_percent / 100.0)) / pl_count) * 100)
                        self.total_progress_changed.emit(overall_pct, f"{pl_idx} / {pl_count} 곡 ({overall_pct}%)")
                    else:
                        overall_pct = int(((url_idx - 1 + (track_percent / 100.0)) / total_urls) * 100)
                        self.total_progress_changed.emit(overall_pct, f"{url_idx} / {total_urls} 곡 ({overall_pct}%)")

                elif status == 'finished':
                    self.track_progress_changed.emit(100, "오디오 변환 및 태그 임베딩 중...")

            outtmpl = os.path.join(
                self.save_dir,
                '%(artist,creator,uploader,channel)s - %(title)s.%(ext)s'
            )

            ydl_holder = [None]

            def check_duplicate(info_dict, *, incomplete=False):
                if self.is_cancelled:
                    raise Exception("DOWNLOAD_CANCELLED")
                if incomplete:
                    return None

                ydl_instance = ydl_holder[0]
                if not ydl_instance:
                    return None

                try:
                    prepared = ydl_instance.prepare_filename(info_dict)
                    base_no_ext, _ = os.path.splitext(prepared)
                    target_path = f"{base_no_ext}.{self.output_format}"
                    filename = os.path.basename(target_path)

                    if os.path.isfile(target_path):
                        # 1. 기존 세션에 기억된 일괄 선택 동작이 있는지 확인
                        if self.session_duplicate_action == 'overwrite':
                            self.log_message.emit(f"기존 파일 덮어쓰기 (일괄 적용): {filename}", "INFO")
                            try:
                                os.remove(target_path)
                            except Exception as e:
                                self.log_message.emit(f"기존 파일 삭제 실패: {e}", "WARNING")
                            return None
                        elif self.session_duplicate_action == 'skip':
                            self.log_message.emit(f"기존 파일 존재로 건너뜀 (일괄 적용): {filename}", "WARNING")
                            summary['skipped'] += 1
                            return f"중복 파일 건너뜀: {filename}"

                        # 2. 사용자에게 팝업으로 의사 확인 (UI 스레드와 동기화)
                        response = {'action': 'skip', 'apply_to_all': False}
                        evt = threading.Event()
                        self.duplicate_prompt_requested.emit(filename, response, evt)
                        evt.wait()

                        action = response.get('action', 'skip')
                        apply_to_all = response.get('apply_to_all', False)

                        if apply_to_all:
                            self.session_duplicate_action = action

                        if action == 'overwrite':
                            self.log_message.emit(f"기존 파일 덮어쓰기 진행: {filename}", "INFO")
                            try:
                                os.remove(target_path)
                            except Exception as e:
                                self.log_message.emit(f"기존 파일 삭제 실패: {e}", "WARNING")
                            return None
                        else:
                            self.log_message.emit(f"기존 파일 존재로 건너뜀: {filename}", "WARNING")
                            summary['skipped'] += 1
                            return f"중복 파일 건너뜀: {filename}"
                except Exception as e:
                    log_msg(f"중복 검사 오류: {e}", "WARNING")

                return None

            ydl_opts = {
                'format': 'bestaudio/best',
                'outtmpl': outtmpl,
                'windowsfilenames': True,
                'restrictfilenames': False,
                'noplaylist': False,
                'progress_hooks': [ydl_progress_hook],
                'match_filter': check_duplicate,
                'ffmpeg_location': self.ffmpeg_dir,
                'quiet': True,
                'no_warnings': True,
                'postprocessors': [
                    {
                        'key': 'FFmpegExtractAudio',
                        'preferredcodec': self.output_format,
                        'preferredquality': str(self.settings.get('quality', '0')).rstrip('kK'),
                    }
                ],
            }

            cover_max_size = int(self.settings.get('cover_max_size', 600))
            id3_version = str(self.settings.get('id3_version', '2.3'))
            tagger = CustomAudioTagger(
                crop_square=self.crop_square,
                output_format=self.output_format,
                cover_max_size=cover_max_size,
                id3_version=id3_version,
                logger=lambda msg, lvl: self.log_message.emit(msg, lvl),
                on_success=on_track_success
            )

            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl_holder[0] = ydl
                    ydl.add_post_processor(tagger)
                    ret_code = ydl.download([url])
                    if ret_code == 0:
                        self.log_message.emit(f"처리 완료: {url}", "SUCCESS")
                    else:
                        summary['failed'] += 1
                        self.log_message.emit(f"다운로드 실패 ({ret_code}): {url}", "ERROR")
            except Exception as e:
                err_str = str(e)
                if "DOWNLOAD_CANCELLED" in err_str:
                    self.log_message.emit("다운로드가 취소되었습니다.", "WARNING")
                    break
                else:
                    summary['failed'] += 1
                    self.log_message.emit(f"오류 ({url}): {err_str}", "ERROR")

            # 단일 URL 완료 시 전체 진행률 갱신
            finished_pct = int((url_idx / total_urls) * 100)
            self.total_progress_changed.emit(finished_pct, f"{url_idx} / {total_urls} 곡 ({finished_pct}%)")

        self.total_progress_changed.emit(100, f"{total_urls} / {total_urls} 곡 처리 완료")
        self.finished_summary.emit(summary)
