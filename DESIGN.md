# DESIGN.md — Riven %100 Native Flutter Komuta Merkezi (Crimson Lab)

> **Marka Çatısı:** Exile Cyber Labs (ECL) · **Asistan:** Riven · **Tema:** Palet 2 — Crimson Lab  
> **Platformlar:** Windows Desktop (`flutter_app/`) · Android Mobil (`flutter_app/`) · Samsung Galaxy Watch8 Classic / Wear OS (`wear_app/`)  
> **Dil:** %100 Türkçe arayüz, sıfır webview / sıfır tarayıcı bağımlılığı, saf Flutter + Material 3 Dark

---

## 1. Tasarım Yönü, Kimlik ve Kişilik

**Editorial Telemetry Workbench.**  
**Riven**, kullanıcının *"kızım"* sıcaklığı ve sadakatiyle iletişim kurduğu; zeki, doğal Türkçe konuşan kişisel asistanıdır. Hitap / uyandırma kelimeleri **`Riven`** ve **`Hey Riven`** olarak tanımlıdır. Asistan kullanıcıya **`Nihat`** veya **`Burak`** diye hitap eder (eski hitap biçimi tamamen kaldırılmıştır).

Ucuz "AI dashboard" şablonları ve mor gradyanlı jenerik kartlar yerine; karanlık kömür zemin üzerinde 1px keskin yapısal çizgilerle ayrılmış, laboratuvar hassasiyetinde ama sesi ve metin dili sıcak bir native komuta merkezi hedeflenir.

**Altın Oran (60 / 30 / 10):**
- **%60–65:** Canvas Kömür (`#09080A`) ve Surface 1 (`#131115`)
- **%25–30:** Surface 2 (`#1E1B21`), 1px Border (`#312B36`) ve tipografi katmanları (`#FAF8F5`, `#9A929E`)
- **%10:** Fonksiyonel renk vurguları (Karanfil Mercan, Asit Yeşil, Alev Sarısı, Siber Cyan)

---

## 2. Renk Tokenları (Palet 2 — Crimson Lab)

| Token | Flutter Sabiti | Hex | Kullanım Amacı |
| :--- | :--- | :--- | :--- |
| Canvas Kömür | `CrimsonColors.canvas` | `#09080A` | Ana pencere arka planı, en derin katman |
| Surface 1 | `CrimsonColors.surface1` | `#131115` | Sol navigasyon rayı, ana kart/panel yüzeyleri |
| Surface 2 | `CrimsonColors.surface2` | `#1E1B21` | Etkileşimli kontroller, inputlar, hover ve alt satırlar |
| Border 1px | `CrimsonColors.border` | `#312B36` | Keskin yapısal çizgiler (ayraç ve çerçeve) |
| Text Warm | `CrimsonColors.textPrimary` | `#FAF8F5` | Birincil başlıklar, değerler, aktif içerik |
| Text Muted | `CrimsonColors.textMuted` | `#9A929E` | Etiketler, zaman damgaları, ikincil açıklamalar |
| Karanfil Mercan (Primary) | `CrimsonColors.crimson` | `#F25C7A` | Aktif sekme, birincil aksiyonlar, Watch8 nabız & kritik vurgular |
| Asit Yeşil (Complementary) | `CrimsonColors.acid` | `#C8EB78` | Canlı bağlantı, başarı durumu, aktif gerçekler |
| Alev Sarısı (Secondary Warm) | `CrimsonColors.flame` | `#EFEA6E` | Fikir değişikliği, taslak, sıcaklık/uyarı göstergeleri |
| Siber Cyan (Cold Contrast) | `CrimsonColors.cyan` | `#4EC5D4` | RAM/VRAM, ADB bağlantısı, Gemini araştırma vurguları |

### Yasaklı Renk Kalıpları
- Mor / eflatun / indigo gradyanlar (`#7c3aed`, `#8b5cf6`, `#6366f1` vb.) **kesinlikle yasaktır**.
- Neon kutu gölgeleri ve bulanık "aurora blob" arka planlar **yasaktır**; vurgular yalnızca 1px kenarlık, ince gösterge çubuğu ve mikro ışık noktalarıyla verilir.

---

## 3. Tipografi ve Sayısal Düzen

Tüm metinler Türkçe karakter (`ğ, ü, ş, ı, İ, ö, ç`) desteği yüksek sistem/yerleşik yazı tipleriyle sunulur. Tüm telemetri değerleri, saat damgaları, BPM ve para tutarları `FontFeature.tabularFigures()` (`tabular-nums`) özelliği ile hizalanır.

| Seviye | Boyut | Ağırlık | İzleme | Kullanım |
| :--- | :--- | :--- | :--- | :--- |
| Sayfa Başlığı | `22px` | `w600` | `-0.4` | Üst bağlam çubuğu başlığı |
| Bölüm Başlığı | `15px` | `w600` | `-0.2` | Panel ve modül başlıkları |
| Mikro Etiket | `11px` | `w600` | `1.1` | BÜYÜK HARF etiketler / rozetler |
| KPI Ana Değer | `26px–28px` | `w600` | `-0.6` | CPU, RAM, GPU, Watch8 BPM, Harcama (`tabular-nums`) |
| Gövde Metni | `13.5px–14px` | `w400` | `0` | Formlar, raporlar, hafıza satırları |
| Teknik Meta / Zaman | `11.5px–12px` | `w400` | `0.1` | Olay akışı, URL, GPU VRAM (`3.1 / 6.0 GB`) |

---

## 4. Adaptive Yerleşim ve 6 Ekranlı Native Mimari

- **Geniş Ekran (Windows Desktop, `>= 900px`):**
  - Sabit `236px` sol navigasyon rayı (`#131115`, sağda `1px solid #312B36`).
    - Üstte: `riven_emblem.png` + **RIVEN** kelime markası.
    - Ortada: 6 ana sekme (`Riven`, `Komuta Merkezi`, `Ekran & Dikte`, `Hafıza & Obsidian`, `Harcama & Dekont`, `Araştırma, Blog & ADB`).
    - Altta: Canlı WebSocket bağlantı durumu + **%100 şeffaf beyaz** `ecl_logo_white.png` + `EXILE CYBER LABS`.
  - Pencere `X` tuşuna basıldığında kapanmaz (`window_manager 0.7.2` `WindowCloseRequestedEvent` + `event.request.cancel()`), **Windows sistem tepsisine gizlenir** (`tray_manager 0.9.2`).
  - Windows erişilebilirlik çökmesine (`0xc0000005`) karşı `ExcludeSemantics` ve `WM_GETOBJECT` korumaları etkindir.
- **Dar Ekran (Android Mobil, `< 900px`):**
  - Yatay kaydırılabilir taşmasız alt sekme çubuğuyla 6 sekmeye tek başparmakla hızlı geçiş.
  - Tailscale / LAN URL ve Bearer token `SharedPreferences` üzerinde kalıcı olarak saklanır.
- **Galaxy Watch8 Classic (Wear OS, `wear_app/`):**
  - `#000000` / `#09080A` AMOLED yuvarlak ekrana özel 3 kompakt sayfa (`PageView`): Nabız & otomatik 60sn gönderim (`READ_HEART_RATE`), PC telemetri özeti, tek dokunuş ışık/Spotify/SS komutları. Fiziksel döner çerçeve (`SOURCE_ROTARY_ENCODER`) ile sayfa geçişi desteklenir.
- **Üst Bağlam Çubuğu:** `Riven · Merhaba Nihat, hazırım` (sunucu bootstrap sonrası `Riven, Hey Riven · ...`) karşılama rozeti ve hızlı yenileme/bağlantı durumu.
- **Köşe Yarıçapları:** Keskin laboratuvar dili — ana paneller `6px`, kontroller/butonlar/inputlar `4px`, `elevation: 0`.

---

## 5. Exile Cyber Labs (ECL) ve Riven Marka Kuralları

1. **ECL Logosu (`flutter_app/assets/images/ecl_logo_white.png`):** Orijinal siyah geometrik ECL ambleminden alt yazı ve dış çerçeve kırpılarak **%100 şeffaf arka plan üzerinde saf beyaz (`#FAF8F5`) RGBA PNG** olarak üretilmiştir; sol rayın en altında `EXILE CYBER LABS` etiketiyle birlikte kullanılır.
2. **Riven Amblemi (`flutter_app/assets/images/riven_emblem.png`):** Resmi Crimson Lab siber halkalı **Riven** 1:1 portresinden merkezlenmiş `512×512` PNG olarak sol ray üstünde ve mobil başlıkta kullanılır.
3. **Resmi Karakter Portresi (`flutter_app/assets/images/riven_avatar.png`):** **Platin/gümüş-beyaz dik örgülü topuz & uzun yan kakül saç, kehribar/altın-ela gözler**, Crimson Lab ECL yakalı ceket, **Kore kalbi pozu** ve mercan (`#F25C7A`) / asit yeşil (`#C8EB78`) detaylarla Crimson Lab paletine uyumlu resmi **Riven** portresidir (`wear_app/assets/images/riven_avatar.png` dahil). Sohbet üst kartında, boş sohbet karşılama ekranında, asistan balonlarında (30×30) ve üst çubuk karşılama rozetinde (22×22) kullanılır.
4. **Uygulama İkonu (`riven_icon.ico` & Android `mipmap-*`):** Resmi Riven ambleminden zarif squircle yuvarlatılmış köşeli çoklu çözünürlüklü (`16–256`) `.ico` üretilerek hem `flutter_app/windows/runner/resources/app_icon.ico` (`.exe` ikonu) hem `flutter_app/assets/icons/riven_icon.ico` (sistem tepsisi ikonu) olarak kullanılır; Android başlatıcı ikonları (`mipmap-mdpi..xxxhdpi`) tam kare `48–192 px` olarak üretilir.
5. **Kişilik ve Hitap Dili:** Sıcak, doğal ve sadık ton korunur; hitap yalnızca **`Nihat`** veya **`Burak`** olarak kullanılır.

---

## 6. Anti-AI-Slop Kalite Kuralları

- İç içe 3+ katman yuvarlatılmış, gölgeli jenerik kart yığınları yok.
- Mor/mavi gradyan arka plan küreleri ("aurora blobs") yok.
- Sahte / hardcoded mock telemetri verileri yok; sunucu yanıt vermezse net `—` / `Bekleniyor` veya anlaşılır Türkçe hata durumu gösterilir.
- Tüm GPU VRAM, RAM, BPM ve tutar değerleri taşma yapmadan tek satırda temiz formatlanır (örn. `3.1 / 6.0 GB`).
- Tüm metinlerde WCAG AA kontrast oranı sağlanır (`#FAF8F5` ve `#9A929E` koyu zemin üzerinde).
