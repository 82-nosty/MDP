import os
import json
from typing import Dict, Any
from src.config import BASE_DIR, DEFAULT_DOWNLOAD_DIR

SETTINGS_FILE = os.path.join(BASE_DIR, 'settings.json')

PROFILES = {
    'ios12': {
        'name': 'Apple iPhone / iPad',
        'format': 'm4a',
        'quality': '0',
        'id3_version': '2.3',
        'crop_square': True,
        'cover_max_size': 600,
        'db_provider': 'all',
    },
    'ipod_classic': {
        'name': 'Apple iPod Classic / Video / Nano (컬러)',
        'format': 'm4a',
        'quality': '256',
        'id3_version': '2.3',
        'crop_square': True,
        'cover_max_size': 500,
        'db_provider': 'all',
    },
    'ipod_mono': {
        'name': 'Apple iPod 초기형 / Mini (1G~4G 흑백)',
        'format': 'mp3',
        'quality': '256',
        'id3_version': '2.3',
        'crop_square': True,
        'cover_max_size': -1,
        'db_provider': 'all',
    },
    'iriver_color': {
        'name': 'iRiver 컬러 / 멀티미디어 (Clix, U10, H300 등)',
        'format': 'mp3',
        'quality': '320',
        'id3_version': '2.3',
        'crop_square': True,
        'cover_max_size': 300,
        'db_provider': 'all',
    },
    'iriver_mono': {
        'name': 'iRiver 초기 흑백 플래시 (iFP 전 시리즈, T-시리즈)',
        'format': 'mp3',
        'quality': '192',
        'id3_version': '2.3',
        'crop_square': True,
        'cover_max_size': -1,
        'db_provider': 'all',
    },
    'yepp_color': {
        'name': 'Samsung YEPP 컬러 / DNSe (YP-P2/P3, Q2, T9/T10 등)',
        'format': 'mp3',
        'quality': '320',
        'id3_version': '2.3',
        'crop_square': True,
        'cover_max_size': 500,
        'db_provider': 'all',
    },
    'yepp_mono': {
        'name': 'Samsung YEPP 초기 흑백 플래시 (YP-55, T5/T6, U-시리즈)',
        'format': 'mp3',
        'quality': '192',
        'id3_version': '2.3',
        'crop_square': True,
        'cover_max_size': -1,
        'db_provider': 'all',
    },
    'walkman_modern': {
        'name': 'Sony Walkman 컬러 / NWZ 시리즈 (NWZ-A/S/E, NW-A)',
        'format': 'mp3',
        'quality': '320',
        'id3_version': '2.3',
        'crop_square': True,
        'cover_max_size': 500,
        'db_provider': 'all',
    },
    'walkman_legacy': {
        'name': 'Sony Walkman 초기 스틱 / OLED (NW-E 시리즈 등)',
        'format': 'mp3',
        'quality': '192',
        'id3_version': '2.3',
        'crop_square': True,
        'cover_max_size': -1,
        'db_provider': 'all',
    },
    'cowon_media': {
        'name': 'Cowon BBE 미디어 (D2/D2+, S9, J3, C2 등)',
        'format': 'mp3',
        'quality': '320',
        'id3_version': '2.3',
        'crop_square': True,
        'cover_max_size': 500,
        'db_provider': 'all',
    },
    'cowon_mono': {
        'name': 'Cowon 초기 흑백 플래시 (iAUDIO U2, G3, 4, 5)',
        'format': 'mp3',
        'quality': '192',
        'id3_version': '2.3',
        'crop_square': True,
        'cover_max_size': -1,
        'db_provider': 'all',
    },
    'retro_mp3': {
        'name': '구형 카오디오 / 효도라디오 / 레트로 기기',
        'format': 'mp3',
        'quality': '192',
        'id3_version': '2.3',
        'crop_square': True,
        'cover_max_size': -1,
        'db_provider': 'all',
    },
    'mp3_standard': {
        'name': '표준 고음질 MP3 (CBR 320k)',
        'format': 'mp3',
        'quality': '320',
        'id3_version': '2.3',
        'crop_square': True,
        'cover_max_size': 600,
        'db_provider': 'all',
    },
    'modern': {
        'name': '최신 스마트폰 / PC (M4A 고음질)',
        'format': 'm4a',
        'quality': '0',
        'id3_version': '2.4',
        'crop_square': False,
        'cover_max_size': 1000,
        'db_provider': 'all',
    },
    'archive': {
        'name': '무손실 음원 보관 (FLAC)',
        'format': 'flac',
        'quality': '0',
        'id3_version': '2.4',
        'crop_square': False,
        'cover_max_size': 0,
        'db_provider': 'all',
    }
}

DEFAULT_SETTINGS: Dict[str, Any] = {
    'profile': 'ios12',
    'format': 'm4a',
    'quality': '0',
    'id3_version': '2.3',
    'crop_square': True,
    'cover_max_size': 600,
    'db_provider': 'all',
    'download_dir': DEFAULT_DOWNLOAD_DIR,
    'custom_ffmpeg': '',
    'groq_api_key': '',
    'groq_model': 'openai/gpt-oss-20b',
    'auto_tag_single': True,
    'prompt_on_ai_miss': True,
}

class SettingsManager:
    _instance = None
    _settings: Dict[str, Any] = {}

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = SettingsManager()
            cls._instance.load()
        return cls._instance

    def load(self) -> Dict[str, Any]:
        self._settings = DEFAULT_SETTINGS.copy()
        if os.path.isfile(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
                    saved = json.load(f)
                    self._settings.update(saved)
            except Exception as e:
                print(f"[Warning] Failed to load settings.json: {e}")
        return self._settings

    def save(self, new_settings: Dict[str, Any]) -> bool:
        self._settings.update(new_settings)
        try:
            with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
                json.dump(self._settings, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"[Error] Failed to save settings.json: {e}")
            return False

    def get(self, key: str, default=None):
        return self._settings.get(key, default)

    def set(self, key: str, value: Any):
        self._settings[key] = value

    def reset_to_default(self):
        self._settings = DEFAULT_SETTINGS.copy()
        self.save(self._settings)

    def apply_profile(self, profile_key: str):
        if profile_key in PROFILES:
            prof = PROFILES[profile_key]
            for k in ['format', 'quality', 'id3_version', 'crop_square', 'cover_max_size', 'db_provider']:
                if k in prof:
                    self._settings[k] = prof[k]
            self._settings['profile'] = profile_key

