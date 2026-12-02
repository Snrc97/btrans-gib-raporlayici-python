"""BTRANS XML üretimi, XSD doğrulaması ve ZIP paketleme.

Laravel tarafındaki `BtransGibService::buildTransactionXml()` ile aynı
`<BTRANS><Kayitlar><Kayit>...` yapısını üretir. Böylece panelde üretilen
XML/Excel dökümü ile portala yüklenen paket aynı şemayı kullanır.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from lxml import etree

BTRANS_NS = "http://gib.gov.tr/btrans"


class BtransPaketleyici:
    def __init__(self, xsd_yolu: str):
        self.xsd_yolu = xsd_yolu
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        self.xmlschema = etree.XMLSchema(etree.parse(xsd_yolu, parser))

    def xml_olustur(self, kayitlar: list[dict], cikti_xml_yolu: str, bilgi: str = "GIB BTRANS DOKUMU") -> str:
        kok = etree.Element("{%s}BTRANS" % BTRANS_NS, nsmap={None: BTRANS_NS})
        etree.SubElement(kok, "{%s}Bilgi" % BTRANS_NS).text = bilgi

        if not kayitlar:
            raise ValueError("Paketlenecek BTRANS kaydı yok.")

        ilk = kayitlar[0]
        etree.SubElement(kok, "{%s}KurulusKodu" % BTRANS_NS).text = str(ilk.get("kurulus_kodu", ""))
        etree.SubElement(kok, "{%s}VKN" % BTRANS_NS).text = str(ilk.get("vkn", ""))
        etree.SubElement(kok, "{%s}Unvan" % BTRANS_NS).text = str(ilk.get("unvan", ""))
        etree.SubElement(kok, "{%s}Filtre" % BTRANS_NS).text = str(ilk.get("filtre", "DOKUM (PORTAL)"))
        etree.SubElement(kok, "{%s}KayitSayisi" % BTRANS_NS).text = str(len(kayitlar))

        kayitlar_el = etree.SubElement(kok, "{%s}Kayitlar" % BTRANS_NS)

        for kayit in kayitlar:
            kayit_el = etree.SubElement(kayitlar_el, "{%s}Kayit" % BTRANS_NS)
            alanlar = [
                ("KurulusKodu", kayit.get("kurulus_kodu", "")),
                ("VKN", kayit.get("vkn", "")),
                ("Unvan", kayit.get("unvan", "")),
                ("InternetAdresi", kayit.get("internet_adresi", "")),
                ("Donem", kayit.get("donem", "")),
                ("DosyaNo", kayit.get("dosya_no", "")),
                ("HazirlanmaTarihi", kayit.get("hazirlanma_tarihi", "")),
                ("ToplamIslemSayisi", str(int(kayit.get("toplam_islem_sayisi", 1)))),
                ("ToplamTahsilatTutari", f"{float(kayit.get('toplam_tahsilat', 0)):.2f}"),
            ]
            for etiket, deger in alanlar:
                etree.SubElement(kayit_el, "{%s}%s" % (BTRANS_NS, etiket)).text = str(deger)

        agac = etree.ElementTree(kok)
        agac.write(cikti_xml_yolu, pretty_print=True, xml_declaration=True, encoding="UTF-8")

        return cikti_xml_yolu

    def xsd_dogrula(self, xml_yolu: str) -> tuple[bool, list[str]]:
        xml_doc = etree.parse(xml_yolu, etree.XMLParser(resolve_entities=False, no_network=True))

        if self.xmlschema.validate(xml_doc):
            return True, []

        hatalar = [
            f"Satır {hata.line}: {hata.message}" for hata in self.xmlschema.error_log
        ]

        return False, hatalar

    def zip_olustur(self, xml_yolu: str, zip_yolu: str) -> str:
        Path(zip_yolu).parent.mkdir(parents=True, exist_ok=True)

        with zipfile.ZipFile(zip_yolu, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(xml_yolu, arcname=Path(xml_yolu).name)

        return zip_yolu

    @staticmethod
    def hata_raporu_oku(rapor_yolu: str) -> str:
        """GİB hata raporu (zip/xml/csv/txt) içinden okunabilir metin çıkar."""
        path = Path(rapor_yolu)

        if not path.is_file():
            return ""

        if path.suffix.lower() == ".zip":
            texts: list[str] = []
            with zipfile.ZipFile(path) as zf:
                for name in zf.namelist()[:10]:
                    try:
                        raw = zf.read(name)
                    except Exception:
                        continue
                    texts.append(raw.decode("utf-8", errors="replace")[:4000])
            return "\n".join(texts)[:12000]

        return path.read_text(encoding="utf-8", errors="replace")[:12000]
