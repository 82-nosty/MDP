import json
import re
import time
import urllib.error
import urllib.request
from typing import Optional, Dict, Any, List

from src.config import USER_AGENT
from src.core.settings import SettingsManager

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqMusicAssistant:
    """Groq LLM API를 이용한 음원 검색어 정제 및 음반/커버 후보 자동 매핑 보조기"""
    last_error: Optional[str] = None

    @classmethod
    def get_api_key(cls) -> str:
        return str(SettingsManager.get_instance().get('groq_api_key', '') or '').strip()

    @classmethod
    def get_model(cls) -> str:
        model = str(SettingsManager.get_instance().get('groq_model', 'openai/gpt-oss-20b') or '').strip()
        return model or 'openai/gpt-oss-20b'

    @classmethod
    def is_configured(cls) -> bool:
        return bool(cls.get_api_key())

    @classmethod
    def _call_json_chat(
        cls,
        system_prompt: str,
        user_prompt: str,
        timeout: int = 15,
        reasoning_effort: str = "low",
        max_tokens: int = 1200,
    ) -> Optional[Dict[str, Any]]:
        api_key = cls.get_api_key()
        if not api_key:
            return None

        model = cls.get_model()
        payload: Dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "max_tokens": max_tokens,
        }
        if "gpt-oss" in model.lower():
            payload["reasoning_effort"] = reasoning_effort

        cls.last_error = None
        for attempt in range(2):
            try:
                req = urllib.request.Request(
                    GROQ_CHAT_URL,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                        "User-Agent": USER_AGENT,
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                content = str(body["choices"][0]["message"].get("content") or "").strip()
                if not content:
                    cls.last_error = "빈 응답"
                    return None
                match = re.search(r"\{.*\}", content, re.DOTALL)
                if not match:
                    cls.last_error = "JSON 형식 아님"
                    return None
                return json.loads(match.group(0))
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt == 0:
                    retry_after = e.headers.get("Retry-After") if e.headers else None
                    try:
                        wait_sec = min(float(retry_after), 5.0) if retry_after else 2.5
                    except Exception:
                        wait_sec = 2.5
                    time.sleep(wait_sec)
                    continue
                cls.last_error = f"HTTP {e.code}: {e.reason}"
                print(f"[Groq] API call notice: {cls.last_error}")
                return None
            except Exception as e:
                cls.last_error = str(e)
                print(f"[Groq] API call notice: {e}")
                return None
        return None

    @classmethod
    def refine_search_query(
        cls,
        raw_title: str,
        raw_artist: str = "",
        context: str = "",
    ) -> Optional[Dict[str, str]]:
        """
        유튜브 영상 제목, 챕터명, 업로더명 등에서 공식 음반 DB 검색에 최적인
        (아티스트, 원곡 제목)을 추출/변환.
        """
        if not cls.is_configured() or not raw_title:
            return None

        sys_prompt = (
            "You are a music metadata expert for Apple Music / MusicBrainz search. "
            "Given raw_title (often a YouTube video or chapter title like 'Title - Artist / Vocal' or '[MV] ...') "
            "and optional raw_artist/context, extract the official release title and main composer/artist. "
            "Rules:\n"
            "1. Watch out for 'SongTitle - Artist' format common in Korean playlists (e.g. '소녀A - 시이나 모타' -> title='少女A', artist='椎名もた').\n"
            "2. Strip YouTube noise ([MV], Official, covers) and Vocaloid singer suffixes after '/' (keep only the main producer/artist in its official Apple Music spelling, e.g. '피노키오피' -> 'PinocchioP', '유코피' -> 'Yukopi', '스리이' -> 'すりぃ', '40meterP' -> '40mP').\n"
            "3. ALWAYS translate Korean-localized titles of Japanese/English songs into their official original release title (e.g. '강풍올백' -> '強風オールバック', '연애재판' -> '恋愛裁判', '장난기 기능' -> 'おちゃめ機能', 'T씨의 말을 믿지마' -> 'T氏の話を信じるな', '있지 있지 있지.' -> 'ねぇねぇねぇ。', '라비' -> 'ラヴィ').\n"
            "4. Reply ONLY with a JSON object: {\"artist\": \"...\", \"title\": \"...\"}."
        )
        user_prompt = json.dumps({
            "raw_title": raw_title,
            "raw_artist": raw_artist,
            "context": context,
        }, ensure_ascii=False)

        res = cls._call_json_chat(sys_prompt, user_prompt, reasoning_effort="medium")
        if not isinstance(res, dict):
            return None

        clean_title = str(res.get("title") or "").strip()
        clean_artist = str(res.get("artist") or "").strip()
        if not clean_title:
            return None
        return {"artist": clean_artist, "title": clean_title}

    @classmethod
    def pick_best_candidate(
        cls,
        track_title: str,
        track_artist: str,
        candidates: List[Dict[str, Any]],
        ref_candidate: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        후보 목록 중 입력 곡과 가장 일치하는 공식 음반/커버 후보 1건을 선택.
        확신도(confidence)가 'high'인 경우에만 해당 후보를 반환.
        """
        if not cls.is_configured() or not candidates:
            return None

        compact_cands = []
        for idx, c in enumerate(candidates[:10]):
            compact_cands.append({
                "index": idx,
                "source": c.get("source", ""),
                "title": c.get("title", ""),
                "artist": c.get("artist", ""),
                "album": c.get("album", ""),
                "year": c.get("year", ""),
            })

        ref_info = None
        if ref_candidate:
            ref_info = {
                "source": ref_candidate.get("source", ""),
                "album": ref_candidate.get("album", ""),
                "year": ref_candidate.get("year", ""),
                "artist": ref_candidate.get("artist", ""),
            }

        sys_prompt = (
            "You are a music metadata matcher. Given a target track and candidate releases, "
            "pick the single best matching candidate index (0-based). "
            "If reference_album is provided, prefer candidates from the same album, "
            "storefront source, and script style unless the track clearly belongs to another release. "
            "NEVER pick unrelated songs, remixes with completely different titles, or wrong artists. "
            "Only set confidence to \"high\" if the candidate clearly represents the same song; "
            "otherwise return selected_index: -1 and confidence: \"low\". "
            "Reply ONLY with a JSON object: {\"selected_index\": <int or -1>, \"confidence\": \"high\"|\"low\"}."
        )
        user_prompt = json.dumps({
            "target_title": track_title,
            "target_artist": track_artist,
            "reference_album": ref_info,
            "candidates": compact_cands,
        }, ensure_ascii=False)

        res = cls._call_json_chat(sys_prompt, user_prompt)
        if not isinstance(res, dict):
            return None

        idx = res.get("selected_index")
        conf = str(res.get("confidence") or "").lower()
        if conf == "high" and isinstance(idx, int) and 0 <= idx < len(compact_cands):
            return candidates[idx]
        return None

    @staticmethod
    def _parse_timestamp_seconds(ts: str) -> Optional[float]:
        parts = [p.strip() for p in str(ts or "").split(":")]
        if len(parts) not in (2, 3):
            return None
        try:
            nums = [int(p) for p in parts]
        except ValueError:
            return None
        if len(nums) == 2:
            m, s = nums
            if m < 0 or s < 0 or s >= 60:
                return None
            return float(m * 60 + s)
        h, m, s = nums
        if h < 0 or m < 0 or m >= 60 or s < 0 or s >= 60:
            return None
        return float(h * 3600 + m * 60 + s)

    @classmethod
    def _build_chapter_ranges(cls, raw_tracks: List[Dict[str, Any]], duration: float) -> List[Dict[str, Any]]:
        parsed: List[Dict[str, Any]] = []
        seen_starts = set()
        for item in raw_tracks:
            if not isinstance(item, dict):
                continue
            start = cls._parse_timestamp_seconds(str(item.get("time") or ""))
            if start is None or start < 0 or (duration > 0 and start >= duration - 0.5):
                continue
            if start in seen_starts:
                continue
            title = str(item.get("title") or "").strip()
            artist = str(item.get("artist") or "").strip()
            if not title and not artist:
                continue
            seen_starts.add(start)
            display_title = f"{artist} - {title}" if (artist and title) else (title or artist)
            parsed.append({
                "start_time": start,
                "title": display_title,
                "track_title": title or display_title,
                "artist": artist,
            })

        parsed.sort(key=lambda x: x["start_time"])
        if len(parsed) < 2:
            return []

        chapters: List[Dict[str, Any]] = []
        for i, cur in enumerate(parsed):
            end = parsed[i + 1]["start_time"] if i + 1 < len(parsed) else duration
            if end - cur["start_time"] > 0.2:
                chapters.append({
                    "start_time": cur["start_time"],
                    "end_time": end,
                    "title": cur["title"],
                    "track_title": cur["track_title"],
                    "artist": cur["artist"],
                })
        return chapters if len(chapters) >= 2 else []

    @classmethod
    def _parse_chapters_regex(cls, description: str, duration: float) -> List[Dict[str, Any]]:
        ts_pattern = re.compile(r"(?:\[)?(\b\d{1,2}:\d{2}(?::\d{2})?)(?:\])?")
        matches = list(ts_pattern.finditer(description or ""))
        if len(matches) < 2:
            return []

        raw_tracks: List[Dict[str, Any]] = []
        for i, m in enumerate(matches):
            ts_str = m.group(1)
            seg_start = m.end()
            seg_end = matches[i + 1].start() if i + 1 < len(matches) else len(description)
            segment = description[seg_start:seg_end]
            # 줄바꿈이 있으면 첫 줄만 사용, 양쪽 대괄호/구분자 정리
            first_line = segment.splitlines()[0] if segment.splitlines() else segment
            cleaned = re.sub(r"^[\s\[\]\(\)\-–—|:·•]+|[\s\[\]]+$", "", first_line).strip()
            if not cleaned:
                continue
            title_part, artist_part = cleaned, ""
            if " - " in cleaned:
                left, right = cleaned.split(" - ", 1)
                title_part = left.strip()
                artist_part = right.strip()
            raw_tracks.append({"time": ts_str, "title": title_part, "artist": artist_part})
        return cls._build_chapter_ranges(raw_tracks, duration)

    @classmethod
    def extract_chapters_from_description(
        cls,
        description: str,
        duration: float,
        video_title: str = "",
    ) -> List[Dict[str, Any]]:
        """공식 챕터가 없을 때 영상 설명란의 타임스탬프 트랙리스트를 AI(및 정규식 폴백)로 파싱"""
        if not description or duration <= 0:
            return []
        ts_hits = re.findall(r"\b\d{1,2}:\d{2}(?::\d{2})?\b", description)
        if len(ts_hits) < 2:
            return []

        if cls.is_configured():
            sys_prompt = (
                "You are a tracklist parser for YouTube music compilation/playlist video descriptions. "
                "Extract the chronological list of songs with timestamps from the description. "
                "Handle both inline formats (e.g. '00:00 [ Song - Artist ] 03:14 [ Song2 - Artist2 ]') "
                "and line-by-line formats. Strip brackets and numbering. "
                "If a segment clearly has both song title and artist (e.g. '시차 - 우원재'), "
                "put the song title in 'title' and the artist in 'artist'. "
                "Reply ONLY with JSON: {\"tracks\": [{\"time\": \"MM:SS\", \"title\": \"...\", \"artist\": \"...\"}]}."
            )
            user_prompt = json.dumps({
                "video_title": video_title,
                "description": description[:6000],
            }, ensure_ascii=False)
            res = cls._call_json_chat(sys_prompt, user_prompt, timeout=20, max_tokens=2400)
            if isinstance(res, dict) and isinstance(res.get("tracks"), list):
                ai_chapters = cls._build_chapter_ranges(res["tracks"], duration)
                if len(ai_chapters) >= 2:
                    return ai_chapters

        return cls._parse_chapters_regex(description, duration)

