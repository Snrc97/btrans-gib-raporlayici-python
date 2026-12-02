"""BTRANS portal otomasyonu (Playwright).

Giriş → Paket Gönder → ZIP yükle → Paket Ara → durum sorgula → onayla /
hata raporunu indir akışını yürütür. HTML seçicileri `selectors.py`
üzerinden yapılandırılabilir; portal güncellemelerinde yalnızca seçici
değiştirilir, akış kodu değişmez.
"""

from __future__ import annotations

import time
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from paketleyici import BtransPaketleyici


class BtransBot:
    def __init__(
        self,
        kullanici_kodu: str,
        sifre: str,
        parola: str,
        base_url: str,
        seciciler: dict,
        headless: bool = True,
        timeout_ms: int = 30000,
        poll_interval: int = 30,
        poll_attempts: int = 10,
        cikti_dizini: str = ".",
    ):
        self.kullanici_kodu = kullanici_kodu
        self.sifre = sifre
        self.parola = parola
        self.base_url = base_url.rstrip("/")
        self.seciciler = seciciler
        self.headless = headless
        self.timeout_ms = timeout_ms
        self.poll_interval = poll_interval
        self.poll_attempts = poll_attempts
        self.cikti_dizini = Path(cikti_dizini)
        self.cikti_dizini.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ public
    def paketi_gonder_ve_onayla(self, zip_dosya_yolu: str) -> dict:
        dosya_adi = Path(zip_dosya_yolu).name

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.headless)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            page.set_default_timeout(self.timeout_ms)

            try:
                self._giris_yap(page)

                page.click(self.seciciler["menu_send"])
                page.set_input_files(self.seciciler["file_input"], zip_dosya_yolu)
                page.click(self.seciciler["send_button"])

                try:
                    page.wait_for_selector(self.seciciler["send_success"], timeout=self.timeout_ms)
                except PlaywrightTimeoutError:
                    # Bazı portal sürümlerinde toast yerine yönlendirme olur.
                    page.wait_for_load_state("networkidle")

                return self._paket_onay_bekle(page, dosya_adi)
            except Exception as exc:  # noqa: BLE001 - CLI'ya tek noktadan raporlanır
                ekran = self.cikti_dizini / f"hata_{int(time.time())}.png"
                try:
                    page.screenshot(path=str(ekran), full_page=True)
                except Exception:
                    pass

                return {
                    "ok": False,
                    "status": "error",
                    "message": f"Portal otomasyon hatası: {exc}",
                    "screenshot": str(ekran),
                }
            finally:
                browser.close()

    def paket_durumu_sorgula(self, dosya_adi: str) -> dict:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.headless)
            page = browser.new_context(accept_downloads=True).new_page()
            page.set_default_timeout(self.timeout_ms)

            try:
                self._giris_yap(page)
                satir, durum = self._satir_bul(page, dosya_adi)

                if satir is None:
                    return {
                        "ok": False,
                        "status": "not_found",
                        "message": f"Portalda '{dosya_adi}' paketi bulunamadı.",
                    }

                return {
                    "ok": True,
                    "status": self._durum_esle(durum),
                    "raw_status": durum,
                    "message": durum,
                    "filename": dosya_adi,
                }
            except Exception as exc:  # noqa: BLE001
                return {
                    "ok": False,
                    "status": "error",
                    "message": f"Portal durum sorgusu başarısız: {exc}",
                }
            finally:
                browser.close()

    # ----------------------------------------------------------------- private
    def _giris_yap(self, page) -> None:
        page.goto(self.base_url, wait_until="networkidle")
        page.fill(self.seciciler["login_username"], self.kullanici_kodu)
        page.fill(self.seciciler["login_password"], self.sifre)
        page.fill(self.seciciler["login_passcode"], self.parola)
        page.click(self.seciciler["login_submit"])
        page.wait_for_load_state("networkidle")

    def _paket_onay_bekle(self, page, dosya_adi: str) -> dict:
        son_durum = "processing"
        son_mesaj = "Paket yüklendi, GİB kontrolü bekleniyor."

        for deneme in range(1, self.poll_attempts + 1):
            satir, durum = self._satir_bul(page, dosya_adi)

            if satir is not None:
                son_durum = self._durum_esle(durum)
                son_mesaj = durum

                if son_durum == "approved":
                    return {
                        "ok": True,
                        "status": "approved",
                        "message": "Paket GİB tarafından onaylandı.",
                        "portal_reference": dosya_adi,
                        "poll_attempts": deneme,
                    }

                if son_durum == "rejected":
                    rapor_yolu = self._hata_raporu_indir(page, satir, dosya_adi)
                    rapor_metni = BtransPaketleyici.hata_raporu_oku(rapor_yolu) if rapor_yolu else ""

                    return {
                        "ok": False,
                        "status": "rejected",
                        "message": son_mesaj or "GİB paketi hatalı buldu.",
                        "portal_reference": dosya_adi,
                        "error_report": rapor_yolu,
                        "error_report_text": rapor_metni,
                        "poll_attempts": deneme,
                    }

                if son_durum == "pending_approval":
                    self._paketi_onayla(page, satir, dosya_adi)
                    son_mesaj = "Paket onaylandı, GİB kontrolü bekleniyor."

            if deneme < self.poll_attempts:
                time.sleep(self.poll_interval)

        return {
            "ok": False,
            "status": "timeout",
            "message": f"Paket durumu {self.poll_attempts} denemede kesinleşmedi. Son durum: {son_mesaj}",
            "portal_reference": dosya_adi,
        }

    def _satir_bul(self, page, dosya_adi: str):
        page.click(self.seciciler["menu_search"])

        try:
            arama = page.locator(self.seciciler["search_input"])
            if arama.count() > 0:
                arama.first.fill(dosya_adi)
        except Exception:
            pass

        page.click(self.seciciler["search_button"])
        page.wait_for_timeout(3000)

        satir = page.locator(self.seciciler["row"].format(filename=dosya_adi))

        if satir.count() == 0:
            return None, ""

        hedef = satir.first
        try:
            durum = hedef.locator(self.seciciler["status_cell"]).first.inner_text(timeout=5000).strip()
        except Exception:
            durum = hedef.inner_text(timeout=5000).strip()[:400]

        return hedef, durum

    def _paketi_onayla(self, page, satir, dosya_adi: str) -> None:
        try:
            satir.locator("input[type='checkbox']").first.check()
            page.click(self.seciciler["approve_button"])

            try:
                page.click(self.seciciler["confirm_button"], timeout=5000)
            except PlaywrightTimeoutError:
                pass

            page.wait_for_timeout(2000)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"'{dosya_adi}' paketi onaylanamadı: {exc}") from exc

    def _hata_raporu_indir(self, page, satir, dosya_adi: str) -> str:
        try:
            buton = satir.locator(self.seciciler["error_report_button"]).first

            if buton.count() == 0:
                return ""

            hedef = self.cikti_dizini / f"hata_raporu_{dosya_adi}"

            with page.expect_download(timeout=self.timeout_ms) as indirme_bilgisi:
                buton.click()

            indirme = indirme_bilgisi.value
            suffix = Path(indirme.suggested_filename).suffix or ".zip"
            dosya = hedef.with_name(hedef.name + suffix)
            indirme.save_as(str(dosya))

            return str(dosya)
        except Exception:
            return ""

    @staticmethod
    def _durum_esle(durum: str) -> str:
        metin = (durum or "").lower()

        if "onaylandı" in metin or "onaylandi" in metin or "başarılı" in metin:
            return "approved"
        if "hatalı" in metin or "hatali" in metin or "reddedildi" in metin:
            return "rejected"
        if "onay bekleyen" in metin or "onay bekliyor" in metin:
            return "pending_approval"
        if "kuyruk" in metin or "işlemde" in metin or "islemde" in metin:
            return "processing"

        return "unknown"
