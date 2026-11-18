import os
import datetime
from typing import Optional, Dict, Any
from mutagen.mp4 import MP4, MP4Cover
from mutagen.mp3 import MP3
from mutagen.id3 import (
    ID3, TIT2, TPE1, TALB, TRCK, TYER, TDRC, TCON, APIC, ID3NoHeaderError
)

class AudioTagManager:
    @staticmethod
    def read_tags(filepath: str) -> Dict[str, Any]:
        """파일에서 메타데이터 및 앨범 커버 바이트 추출"""
        ext = os.path.splitext(filepath)[1].lower()
        info = {
            'filepath': filepath,
            'filename': os.path.basename(filepath),
            'format': ext.replace('.', '').upper(),
            'format_str': ext.replace('.', '').upper(),
            'filesize_str': '- MB',
            'mtime_str': '-',
            'duration_str': '0:00',
            'bitrate_str': '- kbps',
            'title': '',
            'artist': '',
            'album': '',
            'track_number': '',
            'year': '',
            'genre': '',
            'cover_bytes': None
        }

        if not os.path.isfile(filepath):
            return info

        try:
            stat = os.stat(filepath)
            size_mb = stat.st_size / (1024 * 1024)
            info['filesize_str'] = f"{size_mb:.1f} MB" if size_mb >= 1.0 else f"{stat.st_size / 1024:.0f} KB"
            mtime = datetime.datetime.fromtimestamp(stat.st_mtime)
            info['mtime_str'] = mtime.strftime("%Y-%m-%d %H:%M")
        except Exception:
            pass

        try:
            if ext == '.m4a':
                mp4 = MP4(filepath)
                # 오디오 기술 속성 (재생시간, 비트레이트)
                length = getattr(mp4.info, 'length', 0)
                bitrate = getattr(mp4.info, 'bitrate', 0)
                if not bitrate and length > 0 and 'stat' in locals():
                    bitrate = int((stat.st_size * 8) / length)
                info['duration_str'] = f"{int(length // 60)}:{int(length % 60):02d}" if length > 0 else "0:00"
                info['bitrate_str'] = f"{int(round(bitrate / 1000))} kbps" if bitrate else "- kbps"
                info['format_str'] = "M4A"

                info['title'] = str(mp4.get('\xa9nam', [''])[0])
                info['artist'] = str(mp4.get('\xa9ART', [''])[0])
                info['album'] = str(mp4.get('\xa9alb', [''])[0])
                info['year'] = str(mp4.get('\xa9day', [''])[0])
                info['genre'] = str(mp4.get('\xa9gen', [''])[0])
                trkn = mp4.get('trkn')
                if trkn and isinstance(trkn[0], tuple):
                    info['track_number'] = str(trkn[0][0]) if trkn[0][0] > 0 else ''
                covr = mp4.get('covr')
                if covr and len(covr) > 0:
                    info['cover_bytes'] = bytes(covr[0])

            elif ext == '.mp3':
                audio = MP3(filepath, ID3=ID3)
                # 오디오 기술 속성 (재생시간, 비트레이트)
                length = getattr(audio.info, 'length', 0)
                bitrate = getattr(audio.info, 'bitrate', 0)
                info['duration_str'] = f"{int(length // 60)}:{int(length % 60):02d}" if length > 0 else "0:00"
                info['bitrate_str'] = f"{int(round(bitrate / 1000))} kbps" if bitrate else "- kbps"
                info['format_str'] = "MP3"

                tags = audio.tags
                if tags:
                    info['title'] = str(tags.get('TIT2', ''))
                    info['artist'] = str(tags.get('TPE1', ''))
                    info['album'] = str(tags.get('TALB', ''))
                    info['track_number'] = str(tags.get('TRCK', ''))
                    info['year'] = str(tags.get('TYER') or tags.get('TDRC') or '')
                    info['genre'] = str(tags.get('TCON', ''))
                    apic_list = tags.getall('APIC')
                    if apic_list:
                        info['cover_bytes'] = bytes(apic_list[0].data)
        except Exception as e:
            print(f"[Warning] Failed to read tags from {filepath}: {e}")

        # 파일명 기반 기본값 보정
        if not info['title']:
            base_name = os.path.splitext(os.path.basename(filepath))[0]
            if ' - ' in base_name:
                parts = base_name.split(' - ', 1)
                info['artist'] = info['artist'] or parts[0].strip()
                info['title'] = parts[1].strip()
            else:
                info['title'] = base_name

        return info

    @staticmethod
    def write_tags(filepath: str, tags: Dict[str, Any], cover_bytes: Optional[bytes] = None, id3_version: str = '2.3') -> bool:
        """파일에 메타데이터 및 앨범 커버 영구 저장"""
        ext = os.path.splitext(filepath)[1].lower()
        if not os.path.isfile(filepath):
            return False

        try:
            if ext == '.m4a':
                mp4 = MP4(filepath)
                mp4['\xa9nam'] = [tags.get('title', '')]
                mp4['\xa9ART'] = [tags.get('artist', '')]
                mp4['\xa9alb'] = [tags.get('album', '')]
                if tags.get('year'):
                    mp4['\xa9day'] = [str(tags['year'])]
                elif '\xa9day' in mp4:
                    del mp4['\xa9day']

                if tags.get('genre'):
                    mp4['\xa9gen'] = [str(tags['genre'])]
                elif '\xa9gen' in mp4:
                    del mp4['\xa9gen']

                trkn_val = str(tags.get('track_number', '')).strip()
                if trkn_val.isdigit():
                    mp4['trkn'] = [(int(trkn_val), 0)]
                elif 'trkn' in mp4:
                    del mp4['trkn']

                if cover_bytes:
                    mp4['covr'] = [MP4Cover(cover_bytes, imageformat=MP4Cover.FORMAT_JPEG)]
                elif 'covr' in mp4:
                    del mp4['covr']
                mp4.save()
                return True

            elif ext == '.mp3':
                try:
                    audio = MP3(filepath, ID3=ID3)
                except ID3NoHeaderError:
                    audio = MP3(filepath)
                    audio.add_tags()

                if audio.tags is None:
                    audio.add_tags()

                v_num = 4 if str(id3_version).strip() == '2.4' else 3
                # ID3v2.3 공식 표준: UTF-8(3) 사용 금지, UTF-16 with BOM(1) 필수
                # ID3v2.4 공식 표준: UTF-8(3) 권장
                enc = 3 if v_num == 4 else 1

                audio.tags.setall('TIT2', [TIT2(encoding=enc, text=tags.get('title', ''))])
                audio.tags.setall('TPE1', [TPE1(encoding=enc, text=tags.get('artist', ''))])
                audio.tags.setall('TALB', [TALB(encoding=enc, text=tags.get('album', ''))])

                trkn_val = str(tags.get('track_number', '')).strip()
                if trkn_val:
                    audio.tags.setall('TRCK', [TRCK(encoding=enc, text=trkn_val)])
                else:
                    audio.tags.delall('TRCK')

                year_val = str(tags.get('year', '')).strip()
                if year_val:
                    if v_num == 3:
                        audio.tags.setall('TYER', [TYER(encoding=enc, text=year_val)])
                        audio.tags.delall('TDRC')
                    else:
                        audio.tags.setall('TDRC', [TDRC(encoding=enc, text=year_val)])
                        audio.tags.delall('TYER')
                else:
                    audio.tags.delall('TYER')
                    audio.tags.delall('TDRC')

                genre_val = str(tags.get('genre', '')).strip()
                if genre_val:
                    audio.tags.setall('TCON', [TCON(encoding=enc, text=genre_val)])
                else:
                    audio.tags.delall('TCON')

                if cover_bytes:
                    audio.tags.setall('APIC', [APIC(
                        encoding=0,  # 하드웨어 파서 호환을 위해 라틴-1 설명 문자열 사용
                        mime='image/jpeg',
                        type=3,
                        desc='Front Cover',
                        data=cover_bytes
                    )])
                else:
                    audio.tags.delall('APIC')

                # ID3 버전 규격에 맞게 저장 (기본값: ID3v2.3)
                audio.save(v2_version=v_num)
                return True
        except Exception as e:
            print(f"[Error] Failed to write tags to {filepath}: {e}")
            return False

        return False

