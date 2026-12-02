"""GİB BTRANS portalı için varsayılan HTML seçicileri.

Portal güncellemelerinde seçiciler değişebilir. Her seçici ortam değişkeni
veya Laravel'den gelen `selectors` JSON'u ile ezilebilir.
"""

import os

DEFAULT_SELECTORS = {
    # Giriş
    "login_username": 'input[name="kullaniciKodu"]',
    "login_password": 'input[name="sifre"]',
    "login_passcode": 'input[name="parola"]',
    "login_submit": 'button[type="submit"]',
    # Paket gönder
    "menu_send": "text=Paket Gönder",
    "file_input": 'input[type="file"]',
    "send_button": "button:has-text('Gönder')",
    "send_success": "text=Paket başarıyla yüklendi",
    # Paket ara / onay
    "menu_search": "text=Paket Ara",
    "search_input": 'input[name="dosyaAdi"]',
    "search_button": "button:has-text('Sorgula')",
    "row": "tr:has-text('{filename}')",
    "status_cell": "td.durum-kolonu",
    "approve_button": "button:has-text('Paket Onayla')",
    "confirm_button": "button:has-text('Evet')",
    "error_report_button": "button.hata-raporu",
    # Durum metinleri
    "status_pending": "Onay Bekleyen",
    "status_error": "Hatalı",
    "status_approved": "Onaylandı",
}


def selectors(overrides: dict | None = None) -> dict:
    """Varsayılanları env (`BTRANS_PORTAL_SELECTOR_*`) ve payload ile birleştir."""
    merged = dict(DEFAULT_SELECTORS)

    for key in merged:
        env_value = os.environ.get(f"BTRANS_PORTAL_SELECTOR_{key.upper()}")
        if env_value:
            merged[key] = env_value

    if overrides:
        for key, value in overrides.items():
            if value:
                merged[key] = value

    return merged
