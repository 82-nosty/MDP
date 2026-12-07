import re
import json
import urllib.request
import urllib.parse
from typing import List, Dict, Any, Optional, Tuple
from src.config import USER_AGENT
from src.core.apple_genres import normalize_apple_genre
from src.core.groq_helper import GroqMusicAssistant


def _strip_brackets(text: str) -> str:
    """제목/아티스트에서 (feat. ...), [Official ...], 【...】 등 괄호 부가정보 제거"""
    return re.sub(r'[\(\[\{【（].*?[\)\]\}】）]', '', str(text or '')).strip()


def _norm_match_text(text: str) -> str:
    """공백 및 문장부호를 제거한 소문자 정규화 비교 키"""
    return re.sub(r'[\s\-_~・·.,!?\'":;/]+', '', str(text or '').lower())


def detect_script(text: str) -> str:
    """문자열의 주요 표기 체계 판별 ('ja_cjk', 'ko', 'latin')"""
    s = str(text or '')
    if re.search(r'[\u3040-\u30ff\u4e00-\u9fff]', s):
        return 'ja_cjk'
    if re.search(r'[\uac00-\ud7a3]', s):
        return 'ko'
    return 'latin'


class MusicDBSearcher:
    """MusicBrainz + 다지역 iTunes 공식 음반 DB 통합 검색기"""

    @classmethod
    def search(cls, title: str, artist: str, limit: int = 5, provider: str = 'all') -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []

        if provider in ('all', 'musicbrainz'):
            mb_results = cls._search_musicbrainz(title, artist, limit=limit)
            results.extend(mb_results)

        if provider in ('all', 'itunes'):
            itunes_results = cls._search_itunes_multiregion(title, artist, limit=limit)
            results.extend(itunes_results)

        # 중복 제거 및 관련도 순 정렬
        deduped = cls._deduplicate_and_rank(results, target_artist=artist, target_title=title)
        return deduped[:max(limit * 3, 15)]

    @classmethod
    def search_with_ai_fallback(
        cls,
        title: str,
        artist: str,
        limit: int = 5,
        provider: str = 'all',
        context: str = '',
    ) -> List[Dict[str, Any]]:
        """일반 검색 결과가 비어 있을 때 Groq AI로 검색어 정제/원어 변환 후 재검색"""
        results = cls.search(title=title, artist=artist, limit=limit, provider=provider)
        if results or not GroqMusicAssistant.is_configured():
            return results

        refined = GroqMusicAssistant.refine_search_query(raw_title=title, raw_artist=artist, context=context)
        if not refined:
            return results

        ai_title = refined.get('title', '')
        ai_artist = refined.get('artist', '')
        if ai_title and (_norm_match_text(ai_title) != _norm_match_text(title) or _norm_match_text(ai_artist) != _norm_match_text(artist)):
            return cls.search(title=ai_title, artist=ai_artist, limit=limit, provider=provider)
        return results

    @classmethod
    def _search_musicbrainz(cls, title: str, artist: str, limit: int = 5) -> List[Dict[str, Any]]:
        candidates = []
        if not title:
            return candidates

        query_parts = []
        if title:
            clean_title = re.sub(r'[\(\[\{].*?[\)\]\}]', '', title).strip()
            query_parts.append(f'recording:"{clean_title or title}"')
        if artist:
            clean_artist = re.sub(r'[\(\[\{].*?[\)\]\}]', '', artist).strip()
            query_parts.append(f'artist:"{clean_artist or artist}"')

        query_str = ' AND '.join(query_parts)
        url = f'https://musicbrainz.org/ws/2/recording?query={urllib.parse.quote(query_str)}&fmt=json&limit={limit}'

        try:
            req = urllib.request.Request(url, headers={
                'User-Agent': USER_AGENT,
                'Accept': 'application/json'
            })
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode('utf-8'))

            for rec in data.get('recordings', []):
                rec_title = rec.get('title')
                artists = rec.get('artist-credit', [])
                rec_artist = artists[0].get('name') if artists else (artist or 'Unknown')

                releases = rec.get('releases', [])
                if not releases:
                    candidates.append({
                        'source': 'MusicBrainz',
                        'title': rec_title,
                        'artist': rec_artist,
                        'album': rec_title,
                        'track_number': '',
                        'year': '',
                        'genre': '',
                        'cover_url': None,
                    })
                else:
                    for rel in releases[:2]:
                        album_title = rel.get('title') or rec_title
                        rel_date = rel.get('date', '')
                        year_match = re.search(r'(19\d{2}|20\d{2})', str(rel_date))
                        year = year_match.group(1) if year_match else ''
                        rel_id = rel.get('id')
                        rg_id = rel.get('release-group', {}).get('id')

                        track_no = ''
                        media = rel.get('media', [])
                        if media and media[0].get('track'):
                            track_no = str(media[0]['track'][0].get('number', ''))

                        cover_url = f'https://coverartarchive.org/release-group/{rg_id}/front-500' if rg_id else (
                            f'https://coverartarchive.org/release/{rel_id}/front-500' if rel_id else None
                        )

                        candidates.append({
                            'source': 'MusicBrainz',
                            'title': rec_title,
                            'artist': rec_artist,
                            'album': album_title,
                            'track_number': track_no,
                            'year': year,
                            'genre': '',
                            'cover_url': cover_url,
                        })
        except Exception as e:
            print(f"[MusicBrainz] Search notice: {e}")

        return candidates

    @staticmethod
    def _parse_itunes_item(item: Dict[str, Any], country: str) -> Dict[str, Any]:
        rec_title = item.get('trackName')
        rec_artist = item.get('artistName')
        album_title = item.get('collectionName') or rec_title
        track_no = str(item.get('trackNumber') or '')
        raw_date = item.get('releaseDate', '')
        year_match = re.search(r'(19\d{2}|20\d{2})', str(raw_date))
        year = year_match.group(1) if year_match else ''

        raw_genre = item.get('primaryGenreName', '')
        genre = normalize_apple_genre(raw_genre, country=country)

        art_url = item.get('artworkUrl100', '')
        if art_url:
            art_url = art_url.replace('100x100bb.jpg', '600x600bb.jpg')

        return {
            'source': f'Apple Music ({country})',
            'country': country,
            'collection_id': item.get('collectionId'),
            'title': rec_title,
            'artist': rec_artist,
            'album': album_title,
            'track_number': track_no,
            'year': year,
            'genre': genre,
            'cover_url': art_url,
        }

    @classmethod
    def lookup_album_tracks(cls, collection_id: Any, country: str = 'KR') -> List[Dict[str, Any]]:
        """iTunes collectionId를 이용해 앨범에 수록된 전체 공식 트랙 목록 조회"""
        if not collection_id:
            return []
        cc = (country or 'KR').strip().upper()
        url = f"https://itunes.apple.com/lookup?id={collection_id}&entity=song&country={cc}&lang=ko_kr"
        tracks: List[Dict[str, Any]] = []
        try:
            req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            for item in data.get('results', []):
                if item.get('wrapperType') == 'track' and item.get('trackName'):
                    tracks.append(cls._parse_itunes_item(item, cc))
        except Exception as e:
            print(f"[iTunes {cc}] Album lookup notice: {e}")
        return tracks

    @classmethod
    def _search_itunes_multiregion(cls, title: str, artist: str, limit: int = 5) -> List[Dict[str, Any]]:
        candidates = []
        term = f"{artist} {title}".strip() if artist else title.strip()
        if not term:
            return candidates

        clean_term = _strip_brackets(term)
        query_text = clean_term or term

        has_japanese = bool(re.search(r'[\u3040-\u30ff]', query_text))
        has_hangul = bool(re.search(r'[\uac00-\ud7a3]', query_text))

        # 지역 우선순위 결정:
        # - 일본어(가나) 쿼리: JP 우선 탐색
        # - 그 외 (한국어 곡 및 글로벌 팝): KR, US 우선 탐색
        if has_japanese:
            regions = ['JP', 'US', 'KR']
        elif has_hangul:
            regions = ['KR', 'US', 'JP']
        else:
            regions = ['KR', 'US', 'JP']

        # 쉼표가 포함된 다중 아티스트 표기 시 메인 아티스트 기반 보조 쿼리 준비
        main_artist = artist.split(',')[0].strip() if artist and ',' in artist else ''
        clean_title_only = _strip_brackets(title) or title.strip()
        fallback_term = f"{main_artist} {clean_title_only}".strip() if main_artist else ''

        for country in regions:
            # lang=ko_kr 파라미터를 전달하여 한국어/표준 영문 장르명 및 로컬라이즈된 메타데이터 요청
            url = f"https://itunes.apple.com/search?term={urllib.parse.quote(query_text)}&country={country}&entity=song&lang=ko_kr&limit={limit}"
            try:
                req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
                with urllib.request.urlopen(req, timeout=4) as resp:
                    data = json.loads(resp.read().decode('utf-8'))

                results = data.get('results', [])
                if not results and fallback_term and fallback_term != query_text:
                    fb_url = f"https://itunes.apple.com/search?term={urllib.parse.quote(fallback_term)}&country={country}&entity=song&lang=ko_kr&limit={limit}"
                    req_fb = urllib.request.Request(fb_url, headers={'User-Agent': USER_AGENT})
                    with urllib.request.urlopen(req_fb, timeout=4) as resp_fb:
                        results = json.loads(resp_fb.read().decode('utf-8')).get('results', [])

                # 한국 스토어에서 entity=song으로 음원 미발견 시 media=music으로 추가 탐색
                if not results and country == 'KR':
                    fallback_url = f"https://itunes.apple.com/search?term={urllib.parse.quote(query_text)}&country=KR&media=music&lang=ko_kr&limit={limit}"
                    req2 = urllib.request.Request(fallback_url, headers={'User-Agent': USER_AGENT})
                    with urllib.request.urlopen(req2, timeout=4) as resp2:
                        data2 = json.loads(resp2.read().decode('utf-8'))
                        results = data2.get('results', [])

                for item in results:
                    candidates.append(cls._parse_itunes_item(item, country))
            except Exception as e:
                print(f"[iTunes {country}] Search notice: {e}")

        return candidates

    @classmethod
    def _deduplicate_and_rank(cls, items: List[Dict[str, Any]], target_artist: str, target_title: str) -> List[Dict[str, Any]]:
        norm_artist = target_artist.lower().replace(' ', '')
        norm_title = target_title.lower().replace(' ', '')
        has_japanese_target = bool(re.search(r'[\u3040-\u30ff]', target_artist + target_title))
        has_hangul_target = bool(re.search(r'[\uac00-\ud7a3]', target_artist + target_title))

        scored_items = []
        for item in items:
            cand_artist = item.get('artist', '').lower().replace(' ', '')
            cand_title = item.get('title', '').lower().replace(' ', '')
            source = item.get('source', '')

            score = 0
            # 1. 텍스트 일치도 점수
            if norm_artist and (norm_artist in cand_artist or cand_artist in norm_artist):
                score += 10
            if norm_title and (norm_title in cand_title or cand_title in norm_title):
                score += 5

            # Yorushika <-> ヨルシカ 등 대표 별칭 가중치
            if 'yorushika' in norm_artist and 'ヨルシカ' in cand_artist:
                score += 10
            elif 'ヨルシカ' in norm_artist and 'yorushika' in cand_artist:
                score += 10

            # 2. 국가 및 언어 적합성 점수
            if has_hangul_target:
                if '(KR)' in source:
                    score += 6
                elif '(US)' in source:
                    score += 4
                elif '(JP)' in source:
                    # 한국어 검색 시 일본 스토어 매칭은 번역/오매칭 가능성이 높으므로 감점
                    score -= 5
            elif has_japanese_target:
                if '(JP)' in source:
                    score += 6
                elif '(KR)' in source:
                    score += 2
            else:
                if '(KR)' in source:
                    score += 4
                elif '(US)' in source:
                    score += 4

            item['_score'] = score
            scored_items.append(item)

        # 점수 높은 순으로 먼저 정렬하여 우수 매칭 결과가 중복 제거에서 우선 채택되도록 함
        scored_items.sort(key=lambda x: x.get('_score', 0), reverse=True)

        seen = set()
        deduped = []
        for item in scored_items:
            key = (
                item.get('artist', '').strip().lower(),
                item.get('title', '').strip().lower(),
                item.get('album', '').strip().lower(),
            )
            if key in seen:
                continue
            seen.add(key)
            deduped.append(item)

        return deduped

    @classmethod
    def match_playlist_track(
        cls,
        title: str,
        artist: str,
        ref_candidate: Dict[str, Any],
        cached_album_tracks: Optional[List[Dict[str, Any]]] = None,
        provider: str = 'all',
    ) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], str]:
        """
        플레이리스트 후속 곡에 대해 첫 곡 기준 정보(앨범, 출처/국가, 문자 체계, 연도)를 토대로
        자동 매칭을 시도하고, 불확실하거나 경합이 있을 경우 사용자 선택용 후보 목록을 반환.

        반환값: (selected_candidate_or_None, candidates_list, status)
            status: 'auto' | 'ambiguous' | 'none'
        """
        t_full = _norm_match_text(title)
        t_core = _norm_match_text(_strip_brackets(title))

        # 1. 기준 앨범 트랙 캐시(lookup_album_tracks)에서 정확 매칭 우선 탐색
        if cached_album_tracks and t_core:
            exact_hits = []
            core_hits = []
            for ct in cached_album_tracks:
                c_title = ct.get('title', '')
                c_full = _norm_match_text(c_title)
                c_core = _norm_match_text(_strip_brackets(c_title))
                if t_full and c_full == t_full:
                    exact_hits.append(ct)
                elif c_core and c_core == t_core:
                    core_hits.append(ct)

            if len(exact_hits) == 1:
                return exact_hits[0], exact_hits, 'auto'
            if not exact_hits and len(core_hits) == 1:
                return core_hits[0], core_hits, 'auto'

        # 2. 전체 DB 검색 (1차: 곡의 아티스트+제목, 2차: 기준 아티스트 보완, 3차: Groq AI 정제)
        candidates = cls.search(title=title, artist=artist, limit=5, provider=provider)
        ref_artist = str(ref_candidate.get('artist') or '').strip()
        if not candidates and ref_artist and _norm_match_text(ref_artist) != _norm_match_text(artist):
            candidates = cls.search(title=title, artist=ref_artist, limit=5, provider=provider)
        if not candidates and GroqMusicAssistant.is_configured():
            candidates = cls.search_with_ai_fallback(
                title=title, artist=artist, limit=5, provider=provider,
                context=str(ref_candidate.get('album') or '')
            )

        if not candidates:
            return None, [], 'none'

        ref_album = _norm_match_text(ref_candidate.get('album', ''))
        ref_source = str(ref_candidate.get('source') or '')
        ref_country = str(ref_candidate.get('country') or '')
        ref_year = str(ref_candidate.get('year') or '').strip()
        ref_script = detect_script(f"{ref_candidate.get('title', '')} {ref_candidate.get('artist', '')}")

        scored: List[Tuple[int, Dict[str, Any], bool, bool, bool, bool]] = []
        for c in candidates:
            c_title = str(c.get('title') or '')
            c_full = _norm_match_text(c_title)
            c_core = _norm_match_text(_strip_brackets(c_title))

            title_exact = bool(t_core and (c_full == t_full or c_core == t_core))
            title_partial = title_exact or bool(
                t_core and c_core and len(t_core) >= 2 and (t_core in c_core or c_core in t_core)
            )

            c_album = _norm_match_text(c.get('album', ''))
            album_exact = bool(ref_album and c_album == ref_album)
            source_exact = bool(ref_source and c.get('source') == ref_source)
            country_exact = bool(ref_country and c.get('country') == ref_country)
            c_script = detect_script(f"{c_title} {c.get('artist', '')}")
            script_match = (c_script == ref_script)
            year_exact = bool(ref_year and str(c.get('year') or '').strip() == ref_year)

            score = 0
            score += 100 if album_exact else 0
            score += 40 if source_exact else (15 if country_exact else 0)
            score += 30 if script_match else -20
            score += 25 if title_exact else (10 if title_partial else -60)
            score += 15 if year_exact else 0

            scored.append((score, c, album_exact, source_exact, script_match, title_partial))

        scored.sort(key=lambda x: x[0], reverse=True)
        ranked_candidates = [x[1] for x in scored]

        top_score, top_cand, top_alb, top_src, top_scr, top_tit = scored[0]
        if top_alb and top_src and top_scr and top_tit:
            if len(scored) == 1:
                return top_cand, ranked_candidates, 'auto'
            sec_score, _, sec_alb, sec_src, sec_scr, sec_tit = scored[1]
            # 동일 조건(앨범+출처+스크립트+제목) 경합 후보가 없고 점수 격차가 충분하면 자동 매칭
            if not (sec_alb and sec_src and sec_scr and sec_tit) and (top_score - sec_score >= 10):
                return top_cand, ranked_candidates, 'auto'

        # 정규 매칭으로 모호한 경우, Groq API가 설정되어 있으면 AI 정밀 매칭 시도
        if GroqMusicAssistant.is_configured():
            ai_pick = GroqMusicAssistant.pick_best_candidate(
                track_title=title,
                track_artist=artist,
                candidates=ranked_candidates,
                ref_candidate=ref_candidate,
            )
            if ai_pick:
                return ai_pick, ranked_candidates, 'auto'

        return None, ranked_candidates, 'ambiguous'
