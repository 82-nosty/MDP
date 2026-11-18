import re
import json
import urllib.request
import urllib.parse
from typing import List, Dict, Any
from src.config import USER_AGENT

# 일본어 장르명 -> 표준 한국어/영문 장르명 변환 매핑
GENRE_TRANSLATION_MAP = {
    'ポップ': 'Pop',
    'オルタナティブ': 'Alternative',
    'ロック': 'Rock',
    'アニメ': 'Anime',
    'ヒップホップ': 'Hip-Hop',
    'クラシック': 'Classical',
    'ジャズ': 'Jazz',
    'エレクトロニック': 'Electronic',
    'ダンス': 'Dance',
    '歌謡曲': '가요',
    '演歌': '트로트',
    'サウンドトラック': 'Soundtrack',
    'R&B／ソウル': 'R&B / Soul',
    'レゲエ': 'Reggae',
    'カントリー': 'Country',
    'ブルース': 'Blues',
    'ワールド': 'World',
}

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
        return deduped[:limit * 2]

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

    @classmethod
    def _search_itunes_multiregion(cls, title: str, artist: str, limit: int = 5) -> List[Dict[str, Any]]:
        candidates = []
        term = f"{artist} {title}".strip() if artist else title.strip()
        if not term:
            return candidates

        clean_term = re.sub(r'[\(\[\{].*?[\)\]\}]', '', term).strip()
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

        for country in regions:
            # lang=ko_kr 파라미터를 전달하여 한국어/표준 영문 장르명 및 로컬라이즈된 메타데이터 요청
            url = f"https://itunes.apple.com/search?term={urllib.parse.quote(query_text)}&country={country}&entity=song&lang=ko_kr&limit={limit}"
            try:
                req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
                with urllib.request.urlopen(req, timeout=4) as resp:
                    data = json.loads(resp.read().decode('utf-8'))

                results = data.get('results', [])
                # 한국 스토어에서 entity=song으로 음원 미발견 시 media=music으로 추가 탐색
                if not results and country == 'KR':
                    fallback_url = f"https://itunes.apple.com/search?term={urllib.parse.quote(query_text)}&country=KR&media=music&lang=ko_kr&limit={limit}"
                    req2 = urllib.request.Request(fallback_url, headers={'User-Agent': USER_AGENT})
                    with urllib.request.urlopen(req2, timeout=4) as resp2:
                        data2 = json.loads(resp2.read().decode('utf-8'))
                        results = data2.get('results', [])

                for item in results:
                    rec_title = item.get('trackName')
                    rec_artist = item.get('artistName')
                    album_title = item.get('collectionName') or rec_title
                    track_no = str(item.get('trackNumber') or '')
                    raw_date = item.get('releaseDate', '')
                    year_match = re.search(r'(19\d{2}|20\d{2})', str(raw_date))
                    year = year_match.group(1) if year_match else ''
                    
                    raw_genre = item.get('primaryGenreName', '')
                    genre = GENRE_TRANSLATION_MAP.get(raw_genre, raw_genre)

                    art_url = item.get('artworkUrl100', '')
                    if art_url:
                        art_url = art_url.replace('100x100bb.jpg', '600x600bb.jpg')

                    candidates.append({
                        'source': f'Apple Music ({country})',
                        'title': rec_title,
                        'artist': rec_artist,
                        'album': album_title,
                        'track_number': track_no,
                        'year': year,
                        'genre': genre,
                        'cover_url': art_url,
                    })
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
                item.get('title', '').strip().lower()
            )
            if key in seen:
                continue
            seen.add(key)
            deduped.append(item)

        return deduped
