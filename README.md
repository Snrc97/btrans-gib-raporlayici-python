# BTRANS Portal Otomasyonu

> GİB BTRANS bildirimlerini XML olarak üretir, resmî XSD şemasıyla doğrular, ZIP paketler ve GİB portalına Playwright ile yükleyip onay sürecini takip eder.

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Playwright](https://img.shields.io/badge/playwright-1.45%2B-2EAD33)
![lxml](https://img.shields.io/badge/lxml-5.0%2B-orange)
![Servis](https://img.shields.io/badge/servis-btrans--portal-brightgreen)

Bu depo, GİB BTRANS portalına bildirim gönderen **proje bağımsız bir otomasyon modülüdür**. Herhangi bir Laravel uygulamasındaki `App\Services\BtransPortalService` (veya başka bir çağıran), Python CLI'yi `Symfony Process` ile çalıştırır; kimlik bilgileri komut satırına yazılmaz, `0600` izinli geçici payload dosyasıyla taşınır.

> CLI'ye JSON payload veren herhangi bir uygulama/dil bu modülü kullanabilir. Aşağıdaki Laravel entegrasyonu yalnızca referans örnektir.

---

## İçindekiler

- [Genel Bakış](#genel-bakış)
- [Özellikler](#özellikler)
- [Nasıl Çalışır](#nasıl-çalışır)
- [Dizin Yapısı](#dizin-yapısı)
- [Gereksinimler](#gereksinimler)
- [Kurulum](#kurulum)
- [Yapılandırma](#yapılandırma)
- [Kullanım](#kullanım)
- [Entegrasyon](#entegrasyon)
- [Güvenlik](#güvenlik)
- [Sorun Giderme](#sorun-giderme)
- [Geliştirme](#geliştirme)
- [Lisans](#lisans)

---

## Genel Bakış

> **Kapsam:** Bu servis yalnızca GİB **BTRANS bildirimi** üretir, doğrular ve portala gönderir. Beyanname (KDV, muhtasar, kurumlar vb.) oluşturmaz/göndermez; beyanname muhasebeci tarafından GİB e-Beyanname üzerinden verilir. Laravel panelindeki döküm (Excel/XML) muhasebecinin kontrol ve beyanname sürecine destek olur.

BTRANS portalına bildirim göndermek manuel bir akıştır: paket hazırla, doğrula, yükle, onay bekle, hata varsa raporu indir. Bu servis söz konusu akışı tek komuta indirir:

```text
XML üret → XSD doğrula → ZIP paketle → portala yükle → durum sorgula → onayla / hata raporu indir
```

Servis iki parçadan oluşur:

| Katman | Konum | Görev |
| --- | --- | --- |
| HTTP katmanı | `public/index.php` | Yalnızca sağlık (health) yanıtı döner. Uygulama kodu servis edilmez. |
| Otomasyon katmanı | `private/*.py` | XML/XSD/ZIP üretimi ve Playwright ile portal otomasyonu. |

> `private/` ve `storage/` docroot dışındadır; kök `.htaccess` tüm dizini HTTP erişimine kapatır. Web sunucusunun docroot'u **mutlaka `public/`** olmalıdır.

---

## Özellikler

- **Tek şema:** Laravel `BtransGibService::buildTransactionXml()` ile aynı `<BTRANS><Kayitlar><Kayit>...` yapısını üretir; paneldeki döküm ile portala yüklenen paket aynı şemayı kullanır.
- **Zorunlu XSD doğrulaması:** Geçersiz XML hiçbir zaman portala gönderilmez; doğrulama hataları satır numarasıyla raporlanır.
- **ZIP paketleme:** Üretilen XML tek dosyalık ZIP olarak paketlenir.
- **Dayanıklı otomasyon:** Giriş → Paket Gönder → ZIP yükle → Paket Ara → durum sorgula → gerekirse otomatik onayla → hata raporunu indir.
- **Seçici tabanlı bakım:** Portal HTML'i değiştiğinde akış kodu değil, yalnızca `portal_selectors.py` veya `BTRANS_PORTAL_SELECTORS` değeri güncellenir.
- **Mock mod:** GİB'e gitmeden XML + XSD + ZIP akışını test eder.
- **Makine okunur çıktı:** `stdout`'a tek satır JSON, süreç sonunda anlamlı çıkış kodu.
- **Güvenli kimlik bilgisi taşıma:** Payload `0600` izinle yazılır, iş bitince Laravel tarafından silinir.
- **Tanılama:** Hata anında tam sayfa ekran görüntüsü ve GİB hata raporu `storage/portal` altına kaydedilir.

---

## Nasıl Çalışır

```mermaid
flowchart LR
    A[Laravel<br/>BtransPortalService] -->|0600 payload.json| B[main.py]
    B --> C[lxml: XML üretimi]
    C --> D{XSD doğrulama}
    D -- hata --> E[schema_error / exit 2]
    D -- geçerli --> F[ZIP paketleme]
    F --> G{mock?}
    G -- evet --> H[approved / exit 0]
    G -- hayır --> I[Playwright: portala giriş]
    I --> J[Paket Gönder + ZIP yükle]
    J --> K[Paket Ara + durum sorgula]
    K --> L{Durum}
    L -- Onay Bekleyen --> M[Paket Onayla] --> K
    L -- Onaylandı --> N[approved / exit 0]
    L -- Hatalı --> O[Hata raporunu indir] --> P[rejected / exit 3]
    L -- kesinleşmedi --> Q[timeout / exit 3]
```

1. Laravel, kayıtları ve kimlik bilgilerini JSON payload olarak geçici bir dosyaya yazar.
2. `main.py`, payload'ı okur ve `BtransPaketleyici` ile XML üretir.
3. XML, GİB XSD şemasına göre doğrulanır; hata varsa paket gönderilmez.
4. Geçerli XML ZIP'lenir. `mock` açıksa akış burada başarıyla biter.
5. Gerçek modda Playwright Chromium başlar: giriş yapılır, ZIP yüklenir ve paket aranır.
6. Paket `Onay Bekleyen` durumundaysa otomatik onaylanır; sonuç `poll_attempts` × `poll_interval` boyunca izlenir.
7. Onayda `approved`, hatada `rejected` (hata raporu metniyle), süre dolduğunda `timeout` döner.

---

## Dizin Yapısı

```text
btrans-portal/
├── private/                     # Python kaynağı — HTTP'den erişilemez
│   ├── main.py                  # CLI giriş noktası (send / status)
│   ├── otomasyon.py             # Playwright portal botu
│   ├── paketleyici.py           # XML üretimi, XSD doğrulama, ZIP, hata raporu okuma
│   ├── portal_selectors.py      # Varsayılan HTML seçicileri + override mekanizması
│   ├── install.sh               # venv + Playwright kurulumu
│   ├── requirements.txt         # lxml, playwright
│   └── .venv/                   # Kurulumla oluşur (git dışı)
├── public/                      # Tek HTTP docroot
│   ├── index.php                # GET / → sağlık JSON'u
│   └── .htaccess
├── storage/                     # Çalışma zamanı verisi (git dışı)
│   ├── browsers/                # Playwright Chromium paketi
│   └── portal/                  # XML, ZIP, ekran görüntüsü, hata raporu, last-run.json
├── .htaccess                    # Kök dizin: Require all denied
└── README.md
```

> Kurulum çıktıları (`private/.venv`, `storage/browsers`, `storage/portal`) sürüm kontrolüne **dahil edilmemelidir**.

---

## Gereksinimler

| Bileşen | Sürüm / Not |
| --- | --- |
| İşletim sistemi | Linux (Debian/Ubuntu önerilir) |
| Python | 3.11+ |
| Sistem paketleri | `python3-venv`, `python3-pip` |
| Python kütüphaneleri | `lxml>=5.0`, `playwright>=1.45` |
| Tarayıcı | Playwright Chromium + sistem bağımlılıkları |
| Web sunucu | Apache (`.htaccess`) veya Nginx eşdeğeri; docroot `public/` |
| PHP | 8.x (yalnızca sağlık endpoint'i için) |
| Disk | Chromium ve çıktılar için ~1 GB |

---

## Kurulum

```bash
git clone <repo-url> btrans-portal
cd btrans-portal

# venv + bağımlılıklar + Chromium (root olarak önerilir)
bash private/install.sh

# Web kullanıcısını açıkça belirtmek için
WEB_USER=www bash private/install.sh

# Farklı bir Python yorumlayıcısı için
PYTHON_BIN=python3.11 bash private/install.sh
```

`install.sh` sırasıyla şunları yapar:

1. `private/.venv` sanal ortamını oluşturur.
2. `pip` ve `private/requirements.txt` bağımlılıklarını kurar.
3. `storage/browsers`, `storage/portal` ve `storage/portal/payloads` dizinlerini oluşturur.
4. Root ise: sistem bağımlılıklarını (`playwright install-deps chromium`) kurar, Chromium'u **web kullanıcısı** adına `storage/browsers` altına indirir ve ilgili dizinlerin sahipliğini `WEB_USER`'a verir.
5. Kurulumu `import lxml, playwright` ile doğrular.

### Web sunucu

- Site kökü (docroot): `.../btrans-portal/public`
- Apache için `AllowOverride All` açık olmalıdır (`.htaccess` dosyaları kullanılıyor).
- Nginx kullanıyorsanız `private/`, `storage/` ve kök dizin için `deny all;` eşdeğerini tanımlayın.

### Sağlık kontrolü

```bash
curl -s https://btrans.example.com/
```

```json
{"service":"btrans-portal","status":"ok"}
```

---

## Yapılandırma

Kimlik bilgileri ve servis ayarları çağıran uygulama tarafından (referans: Laravel `config/btrans.php` + `.env`) yönetilir; Python tarafı bu değerleri payload'dan alır. Python'da kimlik bilgisi için ortam değişkeni okunmaz.

### Laravel `.env` anahtarları

| Anahtar | Varsayılan | Açıklama |
| --- | --- | --- |
| `BTRANS_PORTAL_ROOT` | `<laravel-kök>/../btrans-portal` | Bu deponun kök dizini |
| `BTRANS_PORTAL_ENABLED` | `true` | Otomasyonu tamamen açar/kapatır |
| `BTRANS_PORTAL_PYTHON` | `private/.venv/bin/python` (varsa) | Kullanılacak Python yorumlayıcısı |
| `BTRANS_PORTAL_SCRIPT_DIR` | `<kök>/private` | `main.py` dizini |
| `BTRANS_PORTAL_BROWSERS_PATH` | `<kök>/storage/browsers` | `PLAYWRIGHT_BROWSERS_PATH` |
| `BTRANS_PORTAL_OUTPUT_DIR` | `<kök>/storage/portal` | XML, ZIP, ekran görüntüsü çıktıları |
| `BTRANS_PORTAL_URL` | `https://btrans.gib.gov.tr` | Portal adresi |
| `BTRANS_PORTAL_HEADLESS` | `true` | Tarayıcıyı görünmez çalıştırır |
| `BTRANS_PORTAL_TIMEOUT` | `600` | Python süreci toplam zaman aşımı (sn) |
| `BTRANS_PORTAL_BROWSER_TIMEOUT_MS` | `30000` | Playwright işlem zaman aşımı (ms) |
| `BTRANS_PORTAL_POLL_INTERVAL` | `30` | Durum sorguları arası bekleme (sn) |
| `BTRANS_PORTAL_POLL_ATTEMPTS` | `10` | Maksimum durum sorgu denemesi |
| `BTRANS_PORTAL_MOCK` | `false` | `true` iken portala hiç gidilmez |
| `BTRANS_PORTAL_SELECTORS` | `{}` | HTML seçici override'ları (JSON) |
| `BTRANS_KULLANICI_ADI` / `BTRANS_SIFRE` / `BTRANS_PAROLA` | — | GİB portal oturum bilgileri |

Örnek seçici override'ı:

```env
BTRANS_PORTAL_SELECTORS={"login_username":"input[name=\"kullaniciKodu\"]","search_button":"button:has-text('Sorgula')"}
```

### Python tarafı ortam değişkenleri

| Değişken | Açıklama |
| --- | --- |
| `BTRANS_PORTAL_SELECTOR_<KEY>` | Tek bir seçiciyi ezer. Örn. `login_username` → `BTRANS_PORTAL_SELECTOR_LOGIN_USERNAME` |
| `PLAYWRIGHT_BROWSERS_PATH` | Chromium paketinin dizini (Laravel otomatik set eder) |
| `HOME` | Playwright önbellek dizini (Laravel `storage/portal` olarak set eder) |

### Portal HTML seçicileri

Varsayılanlar `private/portal_selectors.py` içindedir. Öncelik sırası:

```text
payload.selectors  >  BTRANS_PORTAL_SELECTOR_* ortam değişkeni  >  DEFAULT_SELECTORS
```

| Anahtar | Varsayılan |
| --- | --- |
| `login_username` | `input[name="kullaniciKodu"]` |
| `login_password` | `input[name="sifre"]` |
| `login_passcode` | `input[name="parola"]` |
| `login_submit` | `button[type="submit"]` |
| `menu_send` | `text=Paket Gönder` |
| `file_input` | `input[type="file"]` |
| `send_button` | `button:has-text('Gönder')` |
| `send_success` | `text=Paket başarıyla yüklendi` |
| `menu_search` | `text=Paket Ara` |
| `search_input` | `input[name="dosyaAdi"]` |
| `search_button` | `button:has-text('Sorgula')` |
| `row` | `tr:has-text('{filename}')` |
| `status_cell` | `td.durum-kolonu` |
| `approve_button` | `button:has-text('Paket Onayla')` |
| `confirm_button` | `button:has-text('Evet')` |
| `error_report_button` | `button.hata-raporu` |

---

## Kullanım

### CLI

```bash
private/.venv/bin/python private/main.py --payload /path/to/payload.json
```

- `--payload` zorunludur.
- `stdout`'a **tek satır JSON** yazılır; başka çıktı üretilmez.
- Komut, herhangi bir çalışma dizininden çalıştırılabilir (modüller `private/` üzerinden çözülür).

### Payload Sözleşmesi

| Alan | Tip | Zorunlu | Varsayılan | Açıklama |
| --- | --- | --- | --- | --- |
| `action` | `string` | Hayır | `send` | `send` veya `status` |
| `rows` | `array<object>` | `send` için evet | — | Gönderilecek BTRANS kayıtları |
| `filename` | `string` | Hayır | `BTRANS_YYYYmmdd_HHMMSS` | Paket/dosya adı |
| `out_dir` | `string` | Hayır | `.` | XML/ZIP/rapor çıktı dizini |
| `xsd_path` | `string` | `send` için evet | kodda `btrans.xsd` yedeği | GİB XSD şemasının yolu; dosya mevcut olmalı |
| `mock` | `boolean` | Hayır | `false` | Portala gitmeden doğrula + paketle |
| `credentials.username` | `string` | Gerçek modda evet | — | GİB kullanıcı kodu |
| `credentials.password` | `string` | Gerçek modda evet | — | GİB şifresi |
| `credentials.passcode` | `string` | Gerçek modda evet | — | GİB parolası |
| `base_url` | `string` | Hayır | `https://btrans.gib.gov.tr` | Portal adresi |
| `selectors` | `object` | Hayır | `{}` | Seçici override'ları |
| `headless` | `boolean` | Hayır | `true` | Görünmez tarayıcı |
| `timeout_ms` | `integer` | Hayır | `30000` | Playwright zaman aşımı |
| `poll_interval` | `integer` | Hayır | `30` | Durum sorgusu aralığı (sn) |
| `poll_attempts` | `integer` | Hayır | `10` | Durum sorgusu deneme sayısı |

### Kayıt Alanları

Her `rows[]` elemanı aşağıdaki alanları taşır:

| Alan | XML karşılığı | Not |
| --- | --- | --- |
| `kurulus_kodu` | `KurulusKodu` | 1–10 hane; paket başlığında ilk kayıttan alınır |
| `vkn` | `VKN` | 10–11 hane; paket başlığında ilk kayıttan alınır |
| `unvan` | `Unvan` | 2–255 karakter; paket başlığında ilk kayıttan alınır |
| `filtre` | `Filtre` (kök) | Paket başlığında ilk kayıttan alınır; varsayılan `DOKUM (PORTAL)` |
| `internet_adresi` | `InternetAdresi` | `http://` veya `https://` ile başlamalı |
| `donem` | `Donem` | `YYYYMM-YYYYMM` (örn. `202601-202611`) |
| `dosya_no` | `DosyaNo` | 1–60 karakter; harf, rakam, `. _ / -` |
| `hazirlanma_tarihi` | `HazirlanmaTarihi` | `YYYYMMDD` (örn. `20261207`) |
| `toplam_islem_sayisi` | `ToplamIslemSayisi` | Pozitif tam sayı, varsayılan `1` |
| `toplam_tahsilat` | `ToplamTahsilatTutari` | `%.2f`; negatif olamaz, en fazla 2 ondalık |

### Örnekler

#### 1) Mock gönderim (güvenli test)

```json
{
  "action": "send",
  "filename": "BTRANS_202611_001",
  "out_dir": "/var/www/btrans-portal/storage/portal",
  "xsd_path": "/var/www/laravel-app/resources/schema/btrans.xsd",
  "mock": true,
  "rows": [
    {
      "kurulus_kodu": "50",
      "vkn": "1234567890",
      "unvan": "ORNEK TICARET A.S.",
      "internet_adresi": "https://example.com",
      "donem": "202601-202611",
      "dosya_no": "BTRANS2026110001",
      "hazirlanma_tarihi": "20261207",
      "toplam_islem_sayisi": 42,
      "toplam_tahsilat": 125000.5
    }
  ]
}
```

```bash
private/.venv/bin/python private/main.py --payload /tmp/btrans-mock.json
```

```json
{"ok": true, "status": "approved", "message": "Mock portal gönderimi: XSD doğrulandı, ZIP üretildi.", "filename": "BTRANS_202611_001", "portal_reference": "BTRANS_202611_001", "xml_path": "/var/www/.../BTRANS_202611_001.xml", "zip_path": "/var/www/.../BTRANS_202611_001.zip", "row_count": 1}
```

#### 2) Gerçek gönderim

`mock` alanını kaldırın ve kimlik bilgilerini ekleyin:

```json
{
  "action": "send",
  "filename": "BTRANS_202611_001",
  "xsd_path": "/var/www/laravel-app/resources/schema/btrans.xsd",
  "out_dir": "/var/www/btrans-portal/storage/portal",
  "credentials": {
    "username": "GIB_KULLANICI_KODU",
    "password": "GIB_SIFRESI",
    "passcode": "GIB_PAROLASI"
  },
  "headless": true,
  "poll_interval": 30,
  "poll_attempts": 10,
  "rows": [
    {
      "kurulus_kodu": "50",
      "vkn": "1234567890",
      "unvan": "ORNEK TICARET A.S.",
      "internet_adresi": "https://example.com",
      "donem": "202601-202611",
      "dosya_no": "BTRANS2026110001",
      "hazirlanma_tarihi": "20261207",
      "toplam_islem_sayisi": 42,
      "toplam_tahsilat": 125000.5
    }
  ]
}
```

#### 3) Durum sorgulama

```json
{
  "action": "status",
  "filename": "BTRANS_202611_001",
  "out_dir": "/var/www/btrans-portal/storage/portal",
  "credentials": {
    "username": "GIB_KULLANICI_KODU",
    "password": "GIB_SIFRESI",
    "passcode": "GIB_PAROLASI"
  }
}
```

> `status` sorgusu, payload okunabildiği sürece **exit 0** döner. Sonucun başarılı olup olmadığını JSON'daki `ok` alanından kontrol edin.

#### Üretilen XML

```xml
<?xml version='1.0' encoding='UTF-8'?>
<BTRANS xmlns="http://gib.gov.tr/btrans">
  <Bilgi>GIB BTRANS DOKUMU</Bilgi>
  <KurulusKodu>50</KurulusKodu>
  <VKN>1234567890</VKN>
  <Unvan>ORNEK TICARET A.S.</Unvan>
  <Filtre>DOKUM (PORTAL)</Filtre>
  <KayitSayisi>1</KayitSayisi>
  <Kayitlar>
    <Kayit>
      <KurulusKodu>50</KurulusKodu>
      <VKN>1234567890</VKN>
      <Unvan>ORNEK TICARET A.S.</Unvan>
      <InternetAdresi>https://example.com</InternetAdresi>
      <Donem>202601-202611</Donem>
      <DosyaNo>BTRANS2026110001</DosyaNo>
      <HazirlanmaTarihi>20261207</HazirlanmaTarihi>
      <ToplamIslemSayisi>42</ToplamIslemSayisi>
      <ToplamTahsilatTutari>125000.50</ToplamTahsilatTutari>
    </Kayit>
  </Kayitlar>
</BTRANS>
```

ZIP paketi tek bir XML dosyası içerir.

### Çıktı ve Çıkış Kodları

| Çıkış kodu | Anlam |
| --- | --- |
| `0` | Gönderim onaylandı (`approved`) veya `status` sorgusu tamamlandı |
| `2` | Kullanım hatası, payload okunamadı, XSD yüklenemedi/doğrulanamadı (`schema_error`) |
| `3` | Portal otomasyonu başarısız (`rejected`, `timeout`, beklenmeyen hata) |

| `status` | Anlam |
| --- | --- |
| `approved` | Paket GİB tarafından onaylandı |
| `pending_approval` | Portalda onay bekliyor; otomasyon onaylar |
| `processing` | Kuyrukta / işlemde |
| `rejected` | GİB paketi hatalı buldu; `error_report` ve `error_report_text` döner |
| `timeout` | Durum `poll_attempts` içinde kesinleşmedi |
| `not_found` | Portalda paket satırı bulunamadı |
| `unknown` | Portal durum metni eşlenemedi (`raw_status` alanına bakın) |
| `schema_error` | XML/XSD doğrulaması başarısız; paket gönderilmedi |
| `error` | Beklenmeyen otomasyon hatası (`screenshot` yolu dönebilir) |
| `disabled` / `unavailable` | Laravel `BTRANS_PORTAL_ENABLED=false` veya Python bağımlılıkları hazır değil (Python çalışmadan döner) |

Ek alanlar: `message`, `errors[]`, `portal_reference`, `poll_attempts`, `xml_path`, `zip_path`, `row_count`, `raw_status`.

---

## Entegrasyon

```text
AdminBtransController / BtransGibService
        │
        ▼
BtransPortalService::sendBatch($rows, $filename)
        │  0600 payload.json
        ▼
private/.venv/bin/python private/main.py --payload ...
        │  stdout: tek satır JSON
        ▼
BtransPortalService → last-run.json + storage/portal çıktıları
```

- Çağıran servis: Laravel uygulamasında `app/Services/BtransPortalService.php`
- Ayar dosyası: Laravel uygulamasında `config/btrans.php`
- `isAvailable()` kontrolü: `main.py` mevcut mu ve `python -c "import lxml, playwright"` başarılı mı?
- Süreç ortamı: `PLAYWRIGHT_BROWSERS_PATH=<kök>/storage/browsers`, `HOME=<çıktı dizini>`
- Zaman aşımı: `BTRANS_PORTAL_TIMEOUT` (varsayılan 600 sn)
- Payload dosyası: `storage/portal/payloads/payload_<random>.json`, `0600`, iş bitince silinir.

İlgili Artisan komutları (Laravel tarafında):

```bash
php artisan btrans:refresh-schema
php artisan btrans:sync-status --limit=200
php artisan btrans:send-monthly --period=2026-11
```

> XML alanlarında değişiklik yapılacaksa **her iki taraf** birlikte güncellenmelidir: `private/paketleyici.py` ve `BtransGibService::buildTransactionXml()`. Aksi halde panel dökümü ile portala giden paket birbirinden ayrışır.

---

## Güvenlik

- **Docroot yalıtımı:** Yalnızca `public/` servis edilir. Kök `.htaccess` (`Require all denied`) ve `private/.htaccess` kaynak erişimini kapatır. Dağıtımda `public/storage` benzeri bir dizin kullanılıyorsa, kendi `.htaccess` dosyasıyla ayrıca kapatılmalıdır. Nginx kullanılıyorsa eşdeğer kurallar zorunludur.
- **Kimlik bilgisi komut satırında yok:** Payload `0600` izinle yazılır, süreç bittiğinde `finally` bloğunda silinir.
- **Sırlar yalnızca Laravel `.env`:** GİB kullanıcı kodu/şifresi/parolası repoya commit edilmez.
- **En az yetki:** Üretimde otomasyon, PHP-FPM kullanıcısı (`WEB_USER`, örn. `www`) olarak çalışır; Chromium root ile başlatılmaz.
- **Hassas çıktılar:** Ekran görüntüleri ve hata raporları kişisel/ticari veri içerebilir; `storage/portal` HTTP'ye kapalıdır, saklama süresi tanımlanmalı ve düzenli temizlenmelidir.
- **Ağ:** Sunucudan yalnızca `btrans.gib.gov.tr` ve gerekli GİB uç noktalarına çıkış izni verilmesi önerilir.

---

## Sorun Giderme

| Belirti | Olası neden | Çözüm |
| --- | --- | --- |
| Laravel `status=unavailable` | venv/bağımlılık yok | `bash private/install.sh`; `private/.venv/bin/python -c "import lxml, playwright"` |
| `Executable doesn't exist at .../chrome` | Tarayıcı yolu uyuşmuyor | `BTRANS_PORTAL_BROWSERS_PATH` ile `PLAYWRIGHT_BROWSERS_PATH` aynı olmalı; Chromium'u aynı dizine kurun |
| `error while loading shared libraries` | Chromium sistem bağımlılıkları eksik | `playwright install-deps chromium` (root) |
| `schema_error` | XSD yolu hatalı, şema eski veya `rows` boş | `errors[]` satırlarını inceleyin; `php artisan btrans:refresh-schema` |
| `timeout` | Portal yavaş veya durum geç işleniyor | `poll_attempts` / `poll_interval` artırın; `BTRANS_PORTAL_TIMEOUT`'u yükseltin |
| Giriş başarısız | Portal HTML'i değişmiş | `storage/portal/hata_*.png` ekran görüntüsüne bakın; `BTRANS_PORTAL_SELECTORS` güncelleyin |
| `not_found` | Dosya adı yanlış veya paket henüz listelenmedi | `filename` değerini ve portal listesini kontrol edin |
| HTTP 403 / kaynak kodu görünüyor | Docroot yanlış | Site kökünü `public/` yapın, `.htaccess` desteğini açın |
| `Permission denied` (storage) | Sahiplik hatalı | `chown -R www:www storage private/.venv` |

---

## Geliştirme

```bash
# Sözdizimi kontrolü
python3 -m compileall private

# Bağımlılıkları güncelleme
private/.venv/bin/pip install -r private/requirements.txt

# Güvenli uçtan uca test
# mock=true payload ile çalıştırın; GİB'e hiçbir istek gitmez.
```

Kurallar:

- Portal akışına **sabit seçici eklemeyin**; `portal_selectors.py` + override mekanizmasını kullanın.
- Yeni XML alanı eklerken sırasıyla `paketleyici.py`, GİB XSD'si ve Laravel `BtransGibService` güncellenmelidir.
- `main.py` yalnızca `stdout`'a JSON yazmalıdır; hata ayrıntıları `message`/`errors` alanlarında dönmelidir.
- Kimlik bilgilerini loglamayın, ekran görüntülerini repoya eklemeyin.

---

## Lisans

Bu depo özel kullanım için geliştirilmiştir; açık kaynak lisansı verilmemiştir. Tüm hakları saklıdır. Yeniden dağıtım veya üçüncü taraf kullanımı için proje sahibinden izin alınmalıdır.
