"""BTRANS portal CLI — Laravel `BtransPortalService` tarafından çağrılır.

Kullanım:
    python3 main.py --payload /path/payload.json

Girdi JSON'u şifre/parola içerdiği için yalnızca 0600 izinli geçici dosyadan
okunur ve iş bitince Laravel tarafından silinir. Çıktı her zaman stdout'a
tek satır JSON olarak yazılır; loglar stderr'e gider.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from otomasyon import BtransBot
from paketleyici import BtransPaketleyici
from portal_selectors import selectors


def _json_yaz(veri: dict) -> None:
    sys.stdout.write(json.dumps(veri, ensure_ascii=False))
    sys.stdout.flush()


def _send(payload: dict) -> tuple[dict, int]:
    rows = payload.get("rows") or []
    filename = str(payload.get("filename") or f"BTRANS_{datetime.now():%Y%m%d_%H%M%S}")
    out_dir = Path(payload.get("out_dir") or ".")
    xsd_path = str(payload.get("xsd_path") or "btrans.xsd")

    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        paketleyici = BtransPaketleyici(xsd_path)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "status": "schema_error", "message": f"XSD yüklenemedi: {exc}", "errors": [str(exc)]}, 2

    xml_path = out_dir / f"{filename}.xml"
    zip_path = out_dir / f"{filename}.zip"

    try:
        paketleyici.xml_olustur(rows, str(xml_path))
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "status": "schema_error", "message": f"XML üretilemedi: {exc}", "errors": [str(exc)]}, 2

    gecerli, hatalar = paketleyici.xsd_dogrula(str(xml_path))

    if not gecerli:
        return {
            "ok": False,
            "status": "schema_error",
            "message": "XML GİB XSD şemasına uygun değil; paket gönderilmedi.",
            "errors": hatalar,
            "xml_path": str(xml_path),
        }, 2

    paketleyici.zip_olustur(str(xml_path), str(zip_path))

    if payload.get("mock"):
        return {
            "ok": True,
            "status": "approved",
            "message": "Mock portal gönderimi: XSD doğrulandı, ZIP üretildi.",
            "filename": filename,
            "portal_reference": filename,
            "xml_path": str(xml_path),
            "zip_path": str(zip_path),
            "row_count": len(rows),
        }, 0

    credentials = payload.get("credentials") or {}

    bot = BtransBot(
        kullanici_kodu=str(credentials.get("username") or ""),
        sifre=str(credentials.get("password") or ""),
        parola=str(credentials.get("passcode") or ""),
        base_url=str(payload.get("base_url") or "https://btrans.gib.gov.tr"),
        seciciler=selectors(payload.get("selectors")),
        headless=bool(payload.get("headless", True)),
        timeout_ms=int(payload.get("timeout_ms") or 30000),
        poll_interval=int(payload.get("poll_interval") or 30),
        poll_attempts=int(payload.get("poll_attempts") or 10),
        cikti_dizini=str(out_dir),
    )

    sonuc = bot.paketi_gonder_ve_onayla(str(zip_path))
    sonuc["filename"] = filename
    sonuc["xml_path"] = str(xml_path)
    sonuc["zip_path"] = str(zip_path)
    sonuc["row_count"] = len(rows)

    if sonuc.get("ok"):
        return sonuc, 0

    return sonuc, 3


def _status(payload: dict) -> tuple[dict, int]:
    filename = str(payload.get("filename") or "")

    if filename == "":
        return {"ok": False, "status": "error", "message": "Sorgulanacak dosya adı boş."}, 2

    credentials = payload.get("credentials") or {}

    bot = BtransBot(
        kullanici_kodu=str(credentials.get("username") or ""),
        sifre=str(credentials.get("password") or ""),
        parola=str(credentials.get("passcode") or ""),
        base_url=str(payload.get("base_url") or "https://btrans.gib.gov.tr"),
        seciciler=selectors(payload.get("selectors")),
        headless=bool(payload.get("headless", True)),
        timeout_ms=int(payload.get("timeout_ms") or 30000),
        cikti_dizini=str(payload.get("out_dir") or "."),
    )

    return bot.paket_durumu_sorgula(filename), 0


def main() -> int:
    if "--payload" not in sys.argv:
        _json_yaz({"ok": False, "status": "error", "message": "--payload zorunlu."})
        return 2

    payload_path = sys.argv[sys.argv.index("--payload") + 1]

    try:
        payload = json.loads(Path(payload_path).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        _json_yaz({"ok": False, "status": "error", "message": f"Payload okunamadı: {exc}"})
        return 2

    action = str(payload.get("action") or "send")

    try:
        if action == "status":
            sonuc, kod = _status(payload)
        else:
            sonuc, kod = _send(payload)
    except Exception as exc:  # noqa: BLE001
        sonuc, kod = {"ok": False, "status": "error", "message": f"Beklenmeyen hata: {exc}"}, 3

    _json_yaz(sonuc)

    return kod


if __name__ == "__main__":
    raise SystemExit(main())
