import io
import re
import urllib.request
from typing import Optional
from PIL import Image
from src.config import USER_AGENT

def sanitize_filename(name: str) -> str:
    """윈도우 파일 시스템에서 금지된 특수문자 치환 (\ / : * ? " < > |)"""
    cleaned = re.sub(r'[\\/:*?"<>|]', '_', name)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip('. ')
    return cleaned if cleaned else 'Unknown'

def process_image_to_jpeg_bytes(data: bytes, crop_square: bool = True, max_size: int = 0) -> Optional[bytes]:
    """이미지 바이너리를 받아 중앙 1:1 크롭 및 리사이즈 후 레거시 호환 베이스라인 JPEG 바이트로 인코딩"""
    if not data or max_size == -1:
        return None
    try:
        img = Image.open(io.BytesIO(data))
        img = img.convert('RGB')

        if crop_square:
            w, h = img.size
            if w != h:
                side = min(w, h)
                left = (w - side) // 2
                top = (h - side) // 2
                right = left + side
                bottom = top + side
                img = img.crop((left, top, right, bottom))

        if max_size > 0:
            w, h = img.size
            if w > max_size or h > max_size:
                resample_filter = getattr(Image, 'Resampling', Image).LANCZOS
                img.thumbnail((max_size, max_size), resample_filter)

        out_io = io.BytesIO()
        # 레거시 기기(소니 워크맨, 아이팟, 코원 등) 호환을 위해 progressive=False(Baseline JPEG) 강제 적용
        # 500px 이하 소형 기기용은 50KB 내외로 가볍게 압축하여 메모리 버퍼 오버플로우 방지
        jpg_quality = 85 if (0 < max_size <= 500) else 92
        img.save(out_io, format='JPEG', quality=jpg_quality, optimize=True, progressive=False)
        return out_io.getvalue()
    except Exception as e:
        print(f"[Warning] Image processing failed: {e}")
        return None

def fetch_url_bytes(url: str, headers: Optional[dict] = None, timeout: int = 10) -> Optional[bytes]:
    """URL에서 바이너리 데이터 다운로드"""
    if not url:
        return None
    default_headers = {'User-Agent': USER_AGENT}
    if headers:
        default_headers.update(headers)
    try:
        req = urllib.request.Request(url, headers=default_headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except Exception as e:
        print(f"[Warning] Failed to fetch URL {url}: {e}")
        return None

