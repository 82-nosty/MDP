import os
import re
import subprocess
import threading
import traceback
from datetime import datetime
from typing import Optional, Dict, Any, List, Callable

import yt_dlp
from yt_dlp.postprocessor.common import PostProcessor
from PyQt5.QtCore import QThread, pyqtSignal

from src.config import USER_AGENT
from src.core.settings import SettingsManager
from src.core.logger import log_msg
from src.core.tagger import AudioTagManager
from src.core.music_db import MusicDBSearcher, _norm_match_text, _strip_brackets
from src.core.groq_helper import GroqMusicAssistant
from src.core.image_utils import fetch_url_bytes, process_image_to_jpeg_bytes, sanitize_filename

class CustomAudioTagger(PostProcessor):
    def __init__(self, ydl=None, crop_square: bool = True, output_format: str = 'm4a',
                 cover_max_size: int = 600, id3_version: str = '2.3', logger=None,
                 on_success=None, metadata_resolver: Optional[Callable[[Dict[str, Any]], Optional[Dict[str, Any]]]] = None):
        super().__init__(ydl)
        self.crop_square = crop_square
        self.output_format = output_format.lower()
        self.cover_max_size = cover_max_size
        self.id3_version = str(id3_version).strip()
        self.logger = logger
        self.on_success = on_success
        self.metadata_resolver = metadata_resolver
        self._cover_cache: Dict[str, Optional[bytes]] = {}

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

        tags = {
            'title': title,
            'artist': artist,
            'album': album,
            'year': year,
            'genre': '',
            'track_number': ''
        }

        if self.metadata_resolver:
            try:
                resolved = self.metadata_resolver(info)
                if resolved:
                    if resolved.get('title'):
                        tags['title'] = str(resolved['title']).strip()
                    if resolved.get('artist'):
                        tags['artist'] = str(resolved['artist']).strip()
                    if resolved.get('album'):
                        tags['album'] = str(resolved['album']).strip()
                    if resolved.get('year'):
                        tags['year'] = str(resolved['year']).strip()
                    if resolved.get('genre'):
                        tags['genre'] = str(resolved['genre']).strip()
                    if resolved.get('track_number'):
                        tags['track_number'] = str(resolved['track_number']).strip()
                    if resolved.get('cover_url'):
                        thumb_url = resolved['cover_url']
            except Exception as e:
                self.log(f"음반 DB 매칭 중 오류 (기본 정보 사용): {e}", "WARNING")

        jpeg_bytes = None
        if self.cover_max_size != -1 and thumb_url:
            if thumb_url in self._cover_cache:
                jpeg_bytes = self._cover_cache[thumb_url]
            else:
                self.log(f"앨범 커버 다운로드 및 크롭 처리 중...", "INFO")
                raw_thumb = fetch_url_bytes(thumb_url)
                if raw_thumb:
                    jpeg_bytes = process_image_to_jpeg_bytes(
                        raw_thumb,
                        crop_square=self.crop_square,
                        max_size=self.cover_max_size
                    )
                if jpeg_bytes is not None:
                    self._cover_cache[thumb_url] = jpeg_bytes
        elif self.cover_max_size == -1:
            self.log("기기 최적화: 앨범 커버 제외 (하드웨어 버퍼 보호)", "INFO")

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
    playlist_metadata_confirm_requested = pyqtSignal(str, int, object, object)  # (플리 제목, 곡 수, response_dict, event)
    playlist_candidate_prompt_requested = pyqtSignal(str, list, object, object)  # (안내문구, 후보목록, response_dict, event)
    subfolder_prompt_requested = pyqtSignal(str, str, object, object)  # (사유 제목, 기본 폴더명, response_dict, event)

    def __init__(self, urls: List[str], save_dir: str, output_format: str,
                 crop_square: bool, ffmpeg_dir: str, split_chapters: bool = False):
        super().__init__()
        self.urls = urls
        self.save_dir = save_dir
        self.output_format = output_format.lower()
        self.crop_square = crop_square
        self.ffmpeg_dir = ffmpeg_dir
        self.split_chapters = split_chapters
        self.settings = SettingsManager.get_instance()
        self.is_cancelled = False
        self.session_duplicate_action: Optional[str] = None

    def cancel(self):
        self.is_cancelled = True

    def _ask_subfolder(self, reason_title: str, default_name: str, base_dir: str) -> str:
        """플레이리스트/다중 URL/다중 챕터 저장 시 하위 폴더 생성 여부를 사용자에게 질의"""
        safe_default = sanitize_filename(str(default_name or '').strip()) or '새 폴더'
        resp = {'create': False, 'folder_name': safe_default}
        evt = threading.Event()
        self.subfolder_prompt_requested.emit(reason_title, safe_default, resp, evt)
        evt.wait()

        if resp.get('create'):
            folder_name = sanitize_filename(str(resp.get('folder_name') or '').strip())
            if folder_name:
                target_dir = os.path.join(base_dir, folder_name)
                os.makedirs(target_dir, exist_ok=True)
                self.log_message.emit(f"하위 폴더 생성 후 저장 진행: {target_dir}", "INFO")
                return target_dir
        return base_dir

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

        batch_save_dir = self.save_dir
        batch_subfolder_created = False
        if total_urls >= 2:
            default_batch_name = f"다운로드_{datetime.now().strftime('%Y%m%d_%H%M')}"
            batch_save_dir = self._ask_subfolder(
                f"여러 동영상 일괄 다운로드 ({total_urls}개)", default_batch_name, self.save_dir
            )
            batch_subfolder_created = (batch_save_dir != self.save_dir)
        last_effective_save_dir = batch_save_dir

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

            last_pl_count = 0
            logged_converting = set()

            def ydl_progress_hook(d):
                nonlocal last_pl_count
                if self.is_cancelled:
                    raise Exception("DOWNLOAD_CANCELLED")

                status = d.get('status')
                info = d.get('info_dict') or {}
                pl_idx = d.get('playlist_index') or info.get('playlist_index') or info.get('playlist_autonumber')
                pl_count = d.get('playlist_count') or info.get('playlist_count') or info.get('n_entries')
                if pl_count and pl_count > 1:
                    last_pl_count = pl_count

                raw_filename = os.path.basename(d.get('filename', ''))
                track_label = os.path.splitext(raw_filename)[0] or info.get('title') or ''

                if status == 'downloading':
                    total_bytes = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
                    downloaded = d.get('downloaded_bytes') or 0
                    speed = d.get('speed') or 0
                    eta = d.get('eta') or 0

                    track_percent = int((downloaded / total_bytes * 100)) if total_bytes > 0 else 0
                    speed_str = f"{speed / 1024 / 1024:.2f} MB/s" if speed else "N/A"
                    eta_str = f"{int(eta)}초" if eta else "계산 중"

                    if track_label:
                        self.status_changed.emit(f"다운로드 중: {track_label}")
                    self.track_progress_changed.emit(track_percent, f"{track_percent}% ({speed_str}, 남은 시간: {eta_str})")

                    if pl_count and pl_count > 1 and pl_idx:
                        overall_pct = int(((pl_idx - 1 + (track_percent / 100.0)) / pl_count) * 100)
                        self.total_progress_changed.emit(overall_pct, f"{pl_idx} / {pl_count} 곡 ({overall_pct}%)")
                    else:
                        overall_pct = int(((url_idx - 1 + (track_percent / 100.0)) / total_urls) * 100)
                        self.total_progress_changed.emit(overall_pct, f"{url_idx} / {total_urls} 곡 ({overall_pct}%)")

                elif status == 'finished':
                    fmt_upper = self.output_format.upper()
                    if track_label:
                        self.status_changed.emit(f"다운로드 중: {track_label}")
                    self.track_progress_changed.emit(100, f"{fmt_upper} 오디오 변환 및 태그 임베딩 중...")
                    if pl_count and pl_count > 1 and pl_idx:
                        overall_pct = int(((pl_idx - 1 + 0.95) / pl_count) * 100)
                        self.total_progress_changed.emit(overall_pct, f"{pl_idx} / {pl_count} 곡 ({overall_pct}%)")
                    if track_label and track_label not in logged_converting:
                        logged_converting.add(track_label)
                        prefix = f"[{pl_idx}/{pl_count}] " if (pl_count and pl_count > 1 and pl_idx) else ""
                        self.log_message.emit(f"{prefix}{fmt_upper} 변환 시작: {track_label}", "INFO")

            effective_save_dir = batch_save_dir

            ydl_holder = [None]

            def _resolve_dup_for_info(info_dict) -> Optional[str]:
                ydl_instance = ydl_holder[0]
                if not ydl_instance:
                    return None
                info_dict.pop('dup_suffix', None)
                prepared = ydl_instance.prepare_filename(info_dict)
                base_no_ext, _ = os.path.splitext(prepared)
                dup_res = self._resolve_duplicate_target(base_no_ext)
                if dup_res is None:
                    summary['skipped'] += 1
                    return f"중복 파일 건너뜀: {os.path.basename(base_no_ext)}.{self.output_format}"
                if dup_res:
                    info_dict['dup_suffix'] = dup_res
                return None

            def check_duplicate(info_dict, *, incomplete=False):
                if self.is_cancelled:
                    raise Exception("DOWNLOAD_CANCELLED")
                if incomplete:
                    return None
                try:
                    return _resolve_dup_for_info(info_dict)
                except Exception as e:
                    log_msg(f"중복 검사 오류: {e}", "WARNING")
                return None

            cover_max_size = int(self.settings.get('cover_max_size', 600))
            id3_version = str(self.settings.get('id3_version', '2.3'))
            db_provider = str(self.settings.get('db_provider', 'all'))

            # 단일 영상 챕터 분할 옵션 활성화 시 챕터 유무 확인 후 분할 저장 처리
            if self.split_chapters:
                handled, ch_count, used_ch_dir = self._try_download_chapters(
                    url=url,
                    url_idx=url_idx,
                    total_urls=total_urls,
                    cover_max_size=cover_max_size,
                    id3_version=id3_version,
                    summary=summary,
                    save_dir=effective_save_dir,
                    allow_subfolder_prompt=not batch_subfolder_created,
                )
                if handled:
                    last_effective_save_dir = used_ch_dir
                    if ch_count > 1:
                        last_pl_count = ch_count
                    if self.is_cancelled:
                        break
                    continue

            pl_meta: Dict[str, Any] = {}
            playlist_resolver = self._prepare_playlist_resolver(
                url,
                db_provider,
                base_dir=effective_save_dir,
                allow_subfolder_prompt=not batch_subfolder_created,
                pl_meta=pl_meta,
            )
            if pl_meta.get('save_dir'):
                effective_save_dir = pl_meta['save_dir']
                last_effective_save_dir = effective_save_dir

            outtmpl = os.path.join(
                effective_save_dir,
                '%(artist,creator,uploader,channel)s - %(title)s%(dup_suffix|)s.%(ext)s'
            )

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
            active_resolver = playlist_resolver
            if active_resolver is None and bool(self.settings.get('auto_tag_single', True)):
                active_resolver = self._build_single_track_resolver(db_provider)

            tagger = CustomAudioTagger(
                crop_square=self.crop_square,
                output_format=self.output_format,
                cover_max_size=cover_max_size,
                id3_version=id3_version,
                logger=lambda msg, lvl: self.log_message.emit(msg, lvl),
                on_success=on_track_success,
                metadata_resolver=active_resolver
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

            # 단일 URL 또는 플레이리스트 완료 시 전체 진행률 갱신
            finished_pct = int((url_idx / total_urls) * 100)
            if last_pl_count > 1 and total_urls == 1:
                self.total_progress_changed.emit(100, f"{last_pl_count} / {last_pl_count} 곡 (100%)")
            else:
                self.total_progress_changed.emit(finished_pct, f"{url_idx} / {total_urls} 곡 ({finished_pct}%)")

        if last_pl_count > 1 and total_urls == 1:
            self.total_progress_changed.emit(100, f"{last_pl_count} / {last_pl_count} 곡 처리 완료")
        else:
            self.total_progress_changed.emit(100, f"{total_urls} / {total_urls} 곡 처리 완료")
        summary['save_dir'] = last_effective_save_dir
        self.finished_summary.emit(summary)

    def _resolve_duplicate_target(self, base_no_ext: str) -> Optional[str]:
        """저장 대상 파일명의 중복 여부를 검사하고 덮어쓰기/번호추가/건너뛰기를 결정"""
        target_path = f"{base_no_ext}.{self.output_format}"
        filename = os.path.basename(target_path)
        if not os.path.isfile(target_path):
            return ""

        if self.session_duplicate_action in ('overwrite', 'rename', 'skip'):
            action = self.session_duplicate_action
            batch_tag = " (일괄 적용)"
        else:
            response = {'action': 'skip', 'apply_to_all': False}
            evt = threading.Event()
            self.duplicate_prompt_requested.emit(filename, response, evt)
            evt.wait()

            action = response.get('action', 'skip')
            if response.get('apply_to_all', False):
                self.session_duplicate_action = action
            batch_tag = ""

        if action == 'overwrite':
            self.log_message.emit(f"기존 파일 덮어쓰기{batch_tag}: {filename}", "INFO")
            try:
                os.remove(target_path)
            except Exception as e:
                self.log_message.emit(f"기존 파일 삭제 실패: {e}", "WARNING")
            return ""
        elif action == 'rename':
            counter = 2
            while os.path.isfile(f"{base_no_ext} ({counter}).{self.output_format}"):
                counter += 1
            suffix = f" ({counter})"
            new_filename = os.path.basename(f"{base_no_ext}{suffix}.{self.output_format}")
            self.log_message.emit(f"번호 붙여 다운로드{batch_tag}: {new_filename}", "INFO")
            return suffix
        else:
            self.log_message.emit(f"기존 파일 존재로 건너뜀{batch_tag}: {filename}", "WARNING")
            return None

    def _build_ffmpeg_audio_args(self) -> List[str]:
        """출력 포맷과 음질 설정에 맞는 FFmpeg 오디오 인코딩 인자 생성"""
        q = str(self.settings.get('quality', '0')).rstrip('kK')
        fmt = self.output_format
        if fmt == 'm4a':
            if q == '0' or not q.isdigit():
                return ['-c:a', 'aac', '-q:a', '2', '-movflags', '+faststart']
            return ['-c:a', 'aac', '-b:a', f'{q}k', '-movflags', '+faststart']
        if fmt == 'mp3':
            if q == '0' or not q.isdigit():
                return ['-c:a', 'libmp3lame', '-q:a', '0']
            return ['-c:a', 'libmp3lame', '-b:a', f'{q}k']
        if fmt == 'flac':
            return ['-c:a', 'flac']
        if fmt == 'opus':
            if q == '0' or not q.isdigit():
                return ['-c:a', 'libopus', '-b:a', '192k']
            return ['-c:a', 'libopus', '-b:a', f'{q}k']
        return ['-c:a', 'aac', '-q:a', '2']

    def _try_download_chapters(
        self,
        url: str,
        url_idx: int,
        total_urls: int,
        cover_max_size: int,
        id3_version: str,
        summary: Dict[str, Any],
        save_dir: Optional[str] = None,
        allow_subfolder_prompt: bool = True,
    ) -> tuple:
        """단일 영상에 챕터가 존재하면 챕터별로 분할 저장. 처리 여부, 챕터 수, 저장 폴더 반환"""
        target_dir = save_dir or self.save_dir
        try:
            probe_opts = {'quiet': True, 'no_warnings': True, 'noplaylist': True}
            with yt_dlp.YoutubeDL(probe_opts) as probe_ydl:
                info = probe_ydl.extract_info(url, download=False)
        except Exception:
            return False, 0, target_dir

        if not info or info.get('_type') == 'playlist':
            return False, 0, target_dir

        chapters = [
            c for c in (info.get('chapters') or [])
            if (c.get('end_time') or 0) - (c.get('start_time') or 0) > 0.2
        ]
        if len(chapters) < 2:
            desc = str(info.get('description') or '')
            duration = float(info.get('duration') or 0)
            if desc and duration > 0:
                self.log_message.emit("공식 챕터 없음 - 영상 설명란 타임스탬프 AI 분석 중...", "INFO")
                chapters = GroqMusicAssistant.extract_chapters_from_description(
                    description=desc,
                    duration=duration,
                    video_title=str(info.get('title') or ''),
                )
                if len(chapters) >= 2:
                    self.log_message.emit(f"설명란에서 챕터 {len(chapters)}개 파싱 완료", "SUCCESS")
        if len(chapters) < 2:
            self.log_message.emit("분할할 챕터가 없어 일반 단일 다운로드로 진행합니다.", "INFO")
            return False, 0, target_dir

        ch_total = len(chapters)
        vid_id = info.get('id') or 'video'
        album_title = str(info.get('title') or 'Unknown Album').strip()
        artist = (
            info.get('artist') or info.get('creator') or
            info.get('uploader') or info.get('channel') or 'Unknown Artist'
        )
        raw_date = str(info.get('release_year') or info.get('release_date') or info.get('upload_date') or '')
        year_match = re.search(r'(19\d{2}|20\d{2})', raw_date)
        year = year_match.group(1) if year_match else ''

        if allow_subfolder_prompt:
            target_dir = self._ask_subfolder(
                f"단일 영상 챕터 분할 ({ch_total}곡)", album_title, target_dir
            )

        self.log_message.emit(f"단일 영상 챕터 {ch_total}개 감지 - 챕터별 분할 저장 시작", "INFO")

        # 1. 원본 최고음질 오디오 1회 다운로드
        tmp_tmpl = os.path.join(target_dir, f"._tmp_chapter_{vid_id}.%(ext)s")

        def ch_progress_hook(d):
            if self.is_cancelled:
                raise Exception("DOWNLOAD_CANCELLED")
            if d.get('status') == 'downloading':
                total_bytes = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
                downloaded = d.get('downloaded_bytes') or 0
                pct = int((downloaded / total_bytes * 100)) if total_bytes > 0 else 0
                speed = d.get('speed') or 0
                speed_str = f"{speed / 1024 / 1024:.2f} MB/s" if speed else "N/A"
                self.status_changed.emit(f"다운로드 중: 원본 오디오 ({ch_total}챕터)")
                self.track_progress_changed.emit(pct, f"{pct}% ({speed_str})")

        dl_opts = {
            'format': 'bestaudio/best',
            'outtmpl': tmp_tmpl,
            'noplaylist': True,
            'progress_hooks': [ch_progress_hook],
            'quiet': True,
            'no_warnings': True,
        }

        raw_audio_path = None
        try:
            with yt_dlp.YoutubeDL(dl_opts) as ydl:
                dl_info = ydl.extract_info(url, download=True)
                raw_audio_path = ydl.prepare_filename(dl_info)
        except Exception as e:
            if "DOWNLOAD_CANCELLED" in str(e):
                self.log_message.emit("다운로드가 취소되었습니다.", "WARNING")
            else:
                summary['failed'] += 1
                self.log_message.emit(f"원본 다운로드 오류 ({url}): {e}", "ERROR")
            return True, ch_total, target_dir

        if not raw_audio_path or not os.path.isfile(raw_audio_path):
            summary['failed'] += 1
            self.log_message.emit("원본 오디오 임시 파일을 찾을 수 없습니다.", "ERROR")
            return True, ch_total, target_dir

        # 2. 커버 이미지 1회 준비
        cover_bytes = None
        thumb_url = info.get('thumbnail')
        if not thumb_url and info.get('thumbnails'):
            thumb_url = info['thumbnails'][-1].get('url')
        if cover_max_size != -1 and thumb_url:
            self.log_message.emit("앨범 커버 다운로드 및 크롭 처리 중...", "INFO")
            raw_thumb = fetch_url_bytes(thumb_url)
            if raw_thumb:
                cover_bytes = process_image_to_jpeg_bytes(
                    raw_thumb, crop_square=self.crop_square, max_size=cover_max_size
                )

        # 3. 챕터별 FFmpeg 분할 및 태깅
        ffmpeg_exe = os.path.join(self.ffmpeg_dir, 'ffmpeg.exe')
        audio_args = self._build_ffmpeg_audio_args()
        fmt_upper = self.output_format.upper()

        try:
            for idx, ch in enumerate(chapters, 1):
                if self.is_cancelled:
                    self.log_message.emit("사용자에 의해 챕터 분할이 중단되었습니다.", "WARNING")
                    break

                ch_title = str(ch.get('title') or f"Chapter {idx:02d}").strip()
                safe_title = sanitize_filename(ch_title)
                base_no_ext = os.path.join(target_dir, safe_title)

                dup_res = self._resolve_duplicate_target(base_no_ext)
                if dup_res is None:
                    summary['skipped'] += 1
                    continue

                out_path = f"{base_no_ext}{dup_res}.{self.output_format}"
                out_name = os.path.basename(out_path)

                start_s = float(ch.get('start_time') or 0.0)
                end_s = float(ch.get('end_time') or 0.0)
                dur_s = round(end_s - start_s, 3)

                pct = int(((idx - 1) / ch_total) * 100)
                self.total_progress_changed.emit(pct, f"{idx} / {ch_total} 곡 ({pct}%)")
                self.status_changed.emit(f"다운로드 중: {ch_title}")
                self.track_progress_changed.emit(100, f"{fmt_upper} 챕터 분할 중...")
                self.log_message.emit(f"[{idx}/{ch_total}] {fmt_upper} 분할 저장: {out_name}", "INFO")

                cmd = [
                    ffmpeg_exe, '-y',
                    '-ss', str(start_s),
                    '-t', str(dur_s),
                    '-i', raw_audio_path,
                    '-vn',
                ]
                cmd.extend(audio_args)
                if dur_s > 1.0:
                    fade_out_st = max(0.0, round(dur_s - 0.3, 3))
                    cmd.extend(['-af', f'afade=t=in:st=0:d=0.1,afade=t=out:st={fade_out_st}:d=0.3'])
                cmd.append(out_path)

                creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
                proc = subprocess.run(
                    cmd, capture_output=True, text=True, encoding='utf-8', errors='ignore',
                    creationflags=creationflags
                )
                if proc.returncode != 0 or not os.path.isfile(out_path):
                    summary['failed'] += 1
                    self.log_message.emit(f"챕터 분할 실패 ({out_name})", "ERROR")
                    continue

                ch_track_title = str(ch.get('track_title') or ch_title).strip()
                ch_artist = str(ch.get('artist') or '').strip()

                tags = {
                    'title': ch_track_title,
                    'artist': ch_artist or artist,
                    'album': album_title,
                    'track_number': str(idx),
                    'year': year,
                    'genre': '',
                }
                ch_cover_bytes = cover_bytes

                if GroqMusicAssistant.is_configured():
                    try:
                        refined = GroqMusicAssistant.refine_search_query(
                            raw_title=ch_track_title, raw_artist=ch_artist, context=album_title
                        )
                        q_title = (refined or {}).get('title') or ch_track_title
                        q_artist = (refined or {}).get('artist') or ch_artist
                        db_provider = str(self.settings.get('db_provider', 'all'))
                        cands = MusicDBSearcher.search(
                            title=q_title, artist=q_artist, limit=5, provider=db_provider
                        )
                        if not cands and q_artist:
                            cands = MusicDBSearcher.search(
                                title=q_title, artist='', limit=5, provider=db_provider
                            )
                        ai_match = GroqMusicAssistant.pick_best_candidate(
                            track_title=q_title, track_artist=q_artist, candidates=cands
                        )
                        if not ai_match and cands and bool(self.settings.get('prompt_on_ai_miss', True)):
                            self.log_message.emit(
                                f"[{idx}/{ch_total}] AI 매칭 불확실 (후보 {len(cands)}건) - 수동 선택 대기: {ch_title}",
                                "WARNING",
                            )
                            cand_resp = {'candidate': None}
                            cand_evt = threading.Event()
                            prompt_msg = (
                                f"[{idx}/{ch_total}] '{ch_title}'\n"
                                f"AI 자동 매칭에 실패했습니다. 아래 후보 중 선택하거나 취소(기본 태그 유지)하세요:"
                            )
                            self.playlist_candidate_prompt_requested.emit(prompt_msg, cands, cand_resp, cand_evt)
                            cand_evt.wait()
                            ai_match = cand_resp.get('candidate')
                        if ai_match:
                            tags['title'] = str(ai_match.get('title') or tags['title']).strip()
                            tags['artist'] = str(ai_match.get('artist') or tags['artist']).strip()
                            tags['album'] = str(ai_match.get('album') or tags['album']).strip()
                            if ai_match.get('year'):
                                tags['year'] = str(ai_match['year']).strip()
                            if ai_match.get('genre'):
                                tags['genre'] = str(ai_match['genre']).strip()
                            if ai_match.get('track_number'):
                                tags['track_number'] = str(ai_match['track_number']).strip()
                            if cover_max_size != -1 and ai_match.get('cover_url'):
                                raw_c = fetch_url_bytes(ai_match['cover_url'])
                                if raw_c:
                                    proc_c = process_image_to_jpeg_bytes(
                                        raw_c, crop_square=self.crop_square, max_size=cover_max_size
                                    )
                                    if proc_c:
                                        ch_cover_bytes = proc_c
                            self.log_message.emit(
                                f"음반 DB / AI 매칭 완료: {tags['artist']} - {tags['title']}", "INFO"
                            )
                        elif GroqMusicAssistant.last_error:
                            self.log_message.emit(
                                f"Groq AI 매칭 실패 ({GroqMusicAssistant.last_error}) - 기본 태그 유지", "WARNING"
                            )
                        else:
                            self.log_message.emit(
                                f"Groq AI 매칭 결과 없음 (후보 {len(cands)}건) - 기본 태그 유지", "INFO"
                            )
                    except Exception as e:
                        self.log_message.emit(f"Groq AI 매칭 건너뜀: {e}", "WARNING")

                if AudioTagManager.write_tags(out_path, tags, ch_cover_bytes, id3_version=id3_version):
                    summary['success'] += 1
                    self.log_message.emit(f"메타데이터 및 커버 임베딩 완료: {out_name}", "SUCCESS")
                else:
                    summary['failed'] += 1
                    self.log_message.emit(f"태그 임베딩 실패: {out_name}", "WARNING")

                done_pct = int((idx / ch_total) * 100)
                self.total_progress_changed.emit(done_pct, f"{idx} / {ch_total} 곡 ({done_pct}%)")
        finally:
            if raw_audio_path and os.path.isfile(raw_audio_path):
                try:
                    os.remove(raw_audio_path)
                except Exception:
                    pass

        return True, ch_total, target_dir

    def _prepare_playlist_resolver(
        self,
        url: str,
        db_provider: str,
        base_dir: Optional[str] = None,
        allow_subfolder_prompt: bool = False,
        pl_meta: Optional[Dict[str, Any]] = None,
    ) -> Optional[Callable[[Dict[str, Any]], Optional[Dict[str, Any]]]]:
        """URL이 플레이리스트인 경우 통합 음반 DB 매칭 여부를 묻고 첫 곡 기준 리졸버 생성"""
        try:
            probe_opts = {
                'quiet': True,
                'no_warnings': True,
                'extract_flat': 'in_playlist',
                'noplaylist': False,
            }
            with yt_dlp.YoutubeDL(probe_opts) as probe_ydl:
                info = probe_ydl.extract_info(url, download=False)
        except Exception:
            return None

        if not info or info.get('_type') != 'playlist':
            return None

        entries = [e for e in (info.get('entries') or []) if e]
        pl_count = len(entries)
        if pl_count < 2:
            return None

        pl_title = str(info.get('title') or '재생목록')
        if pl_meta is not None:
            pl_meta['title'] = pl_title
            pl_meta['count'] = pl_count
        if allow_subfolder_prompt and base_dir:
            chosen_dir = self._ask_subfolder(
                f"플레이리스트 다운로드 ({pl_count}곡)", pl_title, base_dir
            )
            if pl_meta is not None:
                pl_meta['save_dir'] = chosen_dir

        confirm_resp = {'confirm': False}
        evt = threading.Event()
        self.playlist_metadata_confirm_requested.emit(pl_title, pl_count, confirm_resp, evt)
        evt.wait()

        if not confirm_resp.get('confirm', False):
            self.log_message.emit("통합 음반 정보 삽입 안 함 - 기본 메타데이터로 진행합니다.", "INFO")
            return None

        first_entry = entries[0]
        first_id = str(first_entry.get('id') or '')
        first_url = first_entry.get('url') or first_entry.get('webpage_url') or (
            f"https://www.youtube.com/watch?v={first_id}" if first_id else ''
        )

        first_title = first_entry.get('title') or ''
        first_artist = first_entry.get('uploader') or first_entry.get('channel') or ''

        if first_url:
            try:
                self.status_changed.emit("첫 곡 메타데이터 분석 중...")
                with yt_dlp.YoutubeDL({'quiet': True, 'no_warnings': True, 'noplaylist': True}) as single_ydl:
                    detail = single_ydl.extract_info(first_url, download=False)
                    if detail:
                        first_title = detail.get('track') or detail.get('title') or first_title
                        first_artist = (
                            detail.get('artist') or detail.get('creator') or
                            detail.get('uploader') or detail.get('channel') or first_artist
                        )
            except Exception:
                pass

        if not first_title:
            self.log_message.emit("첫 곡 정보를 추출하지 못해 기본 메타데이터로 진행합니다.", "WARNING")
            return None

        self.log_message.emit(f"첫 곡 기준 음반 DB 검색 중: {first_artist} - {first_title}", "INFO")
        first_candidates = MusicDBSearcher.search_with_ai_fallback(
            title=first_title, artist=first_artist, limit=5, provider=db_provider, context=pl_title
        )
        if not first_candidates:
            self.log_message.emit("첫 곡에 대한 음반 DB 검색 결과가 없어 기본 메타데이터로 진행합니다.", "WARNING")
            return None

        prompt_text = (
            f"플레이리스트 첫 곡: {first_artist} - {first_title}\n"
            f"후속 곡 자동 매칭의 기준이 될 음반 정보를 선택하세요 (취소 시 기본 정보 사용):"
        )
        cand_resp = {'candidate': None}
        cand_evt = threading.Event()
        self.playlist_candidate_prompt_requested.emit(prompt_text, first_candidates, cand_resp, cand_evt)
        cand_evt.wait()

        ref_candidate = cand_resp.get('candidate')
        if not ref_candidate:
            self.log_message.emit("기준 음반 선택이 취소되어 기본 메타데이터로 진행합니다.", "INFO")
            return None

        ref_album = ref_candidate.get('album', '')
        ref_source = ref_candidate.get('source', '')
        self.log_message.emit(f"통합 매칭 기준 설정: [{ref_source}] {ref_album}", "SUCCESS")

        cached_album_tracks: List[Dict[str, Any]] = []
        col_id = ref_candidate.get('collection_id')
        if col_id:
            cached_album_tracks = MusicDBSearcher.lookup_album_tracks(
                col_id, ref_candidate.get('country', 'KR')
            )
            if cached_album_tracks:
                self.log_message.emit(f"기준 앨범 전체 트랙 {len(cached_album_tracks)}곡 캐싱 완료", "INFO")

        def resolver(track_info: Dict[str, Any]) -> Optional[Dict[str, Any]]:
            vid_id = str(track_info.get('id') or '')
            pl_idx = track_info.get('playlist_index')
            if (first_id and vid_id == first_id) or pl_idx == 1:
                return ref_candidate

            yt_title = track_info.get('track') or track_info.get('title') or ''
            yt_artist = (
                track_info.get('artist') or track_info.get('creator') or
                track_info.get('uploader') or track_info.get('channel') or ''
            )
            if not yt_title:
                return None

            matched, candidates, status = MusicDBSearcher.match_playlist_track(
                title=yt_title,
                artist=yt_artist,
                ref_candidate=ref_candidate,
                cached_album_tracks=cached_album_tracks,
                provider=db_provider,
            )

            if status == 'auto' and matched:
                self.log_message.emit(
                    f"음반 DB 자동 매칭: {matched.get('artist')} - {matched.get('title')} [{matched.get('album')}]",
                    "INFO"
                )
                return matched

            if status == 'ambiguous' and candidates:
                self.log_message.emit(f"음반 매칭 후보 경합 - 선택 대기: {yt_artist} - {yt_title}", "WARNING")
                idx_prefix = f"[{pl_idx}/{pl_count}] " if pl_idx else ""
                amb_prompt = (
                    f"{idx_prefix}현재 곡: {yt_artist} - {yt_title}\n"
                    f"기준 앨범({ref_album})과 자동 매칭이 불확실합니다. 적용할 항목을 선택하세요 (취소 시 기본 정보 사용):"
                )
                amb_resp = {'candidate': None}
                amb_evt = threading.Event()
                self.playlist_candidate_prompt_requested.emit(amb_prompt, candidates, amb_resp, amb_evt)
                amb_evt.wait()
                chosen = amb_resp.get('candidate')
                if chosen:
                    self.log_message.emit(
                        f"사용자 선택 매칭 적용: {chosen.get('artist')} - {chosen.get('title')}",
                        "INFO"
                    )
                    return chosen
                self.log_message.emit(f"기본 메타데이터 유지: {yt_artist} - {yt_title}", "INFO")
                return None

            self.log_message.emit(f"음반 DB 미발견 (기본 정보 사용): {yt_artist} - {yt_title}", "WARNING")
            return None

        return resolver

    def _build_single_track_resolver(self, db_provider: str) -> Callable[[Dict[str, Any]], Optional[Dict[str, Any]]]:
        """단일 곡 다운로드 시 공식 음반 DB 및 Groq AI를 이용해 자동 메타데이터/커버 매칭"""
        def single_resolver(track_info: Dict[str, Any]) -> Optional[Dict[str, Any]]:
            yt_title = str(track_info.get('track') or track_info.get('title') or '').strip()
            yt_artist = str(
                track_info.get('artist') or track_info.get('creator') or
                track_info.get('uploader') or track_info.get('channel') or ''
            ).strip()
            if not yt_title:
                return None

            if GroqMusicAssistant.is_configured():
                refined = GroqMusicAssistant.refine_search_query(yt_title, yt_artist)
                q_title = (refined or {}).get('title') or yt_title
                q_artist = (refined or {}).get('artist') or yt_artist
                cands = MusicDBSearcher.search_with_ai_fallback(
                    title=q_title, artist=q_artist, limit=5, provider=db_provider
                )
                if not cands and q_artist:
                    cands = MusicDBSearcher.search(
                        title=q_title, artist='', limit=5, provider=db_provider
                    )
                picked = GroqMusicAssistant.pick_best_candidate(
                    track_title=q_title, track_artist=q_artist, candidates=cands
                )
                if not picked and cands and bool(self.settings.get('prompt_on_ai_miss', True)):
                    self.log_message.emit(
                        f"AI 매칭 불확실 (후보 {len(cands)}건) - 수동 선택 대기: {yt_title}",
                        "WARNING",
                    )
                    cand_resp = {'candidate': None}
                    cand_evt = threading.Event()
                    prompt_msg = (
                        f"'{yt_artist} - {yt_title}'\n"
                        f"AI 자동 매칭에 실패했습니다. 아래 후보 중 선택하거나 취소(기본 태그 유지)하세요:"
                    )
                    self.playlist_candidate_prompt_requested.emit(prompt_msg, cands, cand_resp, cand_evt)
                    cand_evt.wait()
                    picked = cand_resp.get('candidate')
                if picked:
                    self.log_message.emit(
                        f"음반 DB / AI 자동 매칭: {picked.get('artist')} - {picked.get('title')} [{picked.get('album')}]",
                        "INFO"
                    )
                    return picked
                return None

            # Groq 미설정 시에도 제목/아티스트가 정확히 일치하는 1위 후보가 있으면 자동 적용
            cands = MusicDBSearcher.search(title=yt_title, artist=yt_artist, limit=5, provider=db_provider)
            if cands:
                top = cands[0]
                t_norm = _norm_match_text(_strip_brackets(yt_title))
                c_norm = _norm_match_text(_strip_brackets(top.get('title', '')))
                a_norm = _norm_match_text(yt_artist)
                ca_norm = _norm_match_text(top.get('artist', ''))
                if t_norm and c_norm == t_norm and a_norm and (a_norm in ca_norm or ca_norm in a_norm):
                    self.log_message.emit(
                        f"음반 DB 자동 매칭: {top.get('artist')} - {top.get('title')} [{top.get('album')}]",
                        "INFO"
                    )
                    return top
            return None

        return single_resolver
