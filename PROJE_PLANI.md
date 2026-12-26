# TeknoCeri – TEKNOFEST Uluslararası İHA (Sabit Kanat) Proje Planı

> **Hedef Yarışma:** TEKNOFEST Uluslararası İnsansız Hava Araçları (İHA) Yarışması – **Sabit Kanat Kategorisi**  
> **Donanım Mimarisi:** **Pixhawk Cube Orange / Cube Orange+** (ArduPlane) + **Raspberry Pi 4 / 5** (Companion Computer) + **Yer Kontrol İstasyonu (GCS PC)**

---

## 1. Sistem Mimarisi ve Görev Paylaşımı

```text
[Kamera (CSI / USB)]
        │
        ▼
┌─────────────────────────────────────────┐
│     Raspberry Pi 4 / 5 (Companion)      │
│  • Görüntü İşleme (Kırmızı & Mavi)      │
│  • Balistik Yük Bırakma Hesabı          │
│  • Görev Durum Makinesi (State Machine) │
│  • Non-Blocking Video Yayını + SD Kayıt │
└──────────┬───────────────────┬──────────┘
           │ MAVLink 2         │ UDP H.264 / HTTP MJPEG
           │ (TELEM2 UART)     │ (+ Telemetri Akışı)
           ▼                   ▼
┌────────────────────┐  ┌──────────────────────────────────┐
│   Cube Orange / +  │  │   Yer Kontrol İstasyonu (PC)     │
│    (ArduPlane)     │  │  • Özel Python GCS Arayüzü       │
│ • Uçuş Stabilite   │  │  • QGroundControl / Mission Plan │
│ • Otonom Kalkış    │  │  • Canlı HUD + Hedef/Yük Takibi  │
│ • Waypoint & İniş  │  └──────────────────────────────────┘
│ • Servo Tetikleme  │
│ • RC Failsafe/RTL  │
└────────────────────┘
```

### Temel Güvenlik İlkesi
- **Görev 1 (Otonom Uçuş & Manevra):** Tamamen Cube Orange (ArduPlane `AUTO` modu) sorumluluğundadır. Raspberry Pi pasif/loglama modundadır.
- **Görev 2 (Hedef Tespiti & Yük Bırakma):** Raspberry Pi hedefi tespit eder, balistik bırakma penceresini hesaplar ve Cube Orange'a `MAV_CMD_DO_SET_SERVO` komutu gönderir.
- **Failsafe:** Raspberry Pi donarsa, yeniden başlarsa veya video bağı koparsa uçak ArduPlane `AUTO` / `RTL` modunda güvenle uçmaya devam eder; pilot RC kumandadan anında devralabilir.

---

## 2. Donanım Bağlantısı ve ArduPlane Parametreleri

### Cube Orange ↔ Raspberry Pi UART (`TELEM2`)
| Cube Orange `TELEM2` | Raspberry Pi GPIO | Not |
|---|---|---|
| `TX` (Pin 2) | `GPIO 15 (RXD)` | Çapraz bağlantı |
| `RX` (Pin 3) | `GPIO 14 (TXD)` | Çapraz bağlantı |
| `GND` (Pin 6) | `GND` | Ortak şase |
| `5V` (Pin 1) | **BAĞLANMAZ** | RPi ayrı 5V/3A+ BEC ile beslenir |

### Önerilen ArduPlane Parametreleri
- `SERIAL2_PROTOCOL = 2` *(MAVLink 2)*
- `SERIAL2_BAUD = 921` *(921600 baud; kablo uzunsa `57` / `115`)*
- `BRD_SER2_RTSCTS = 0` *(Akış kontrolü kapalı)*
- **Yük Servoları (ör. `AUX1` / `MAIN9` ve `AUX2` / `MAIN10`):**
  - `SERVO9_FUNCTION = 0` *(Mavi hedefe → Kırmızı yük bırakma servosu)*
  - `SERVO10_FUNCTION = 0` *(Kırmızı hedefe → Mavi yük bırakma servosu)*
  - `MAV_CMD_DO_SET_SERVO` ile kilitli PWM (örn. `1100 µs`) → bırakma PWM (örn. `1900 µs`).

---

## 3. Görev 2 Mantığı: Hedef – Yük Eşleşmesi ve Balistik Hesap

| Hedef | Boyut | Bırakılacak Yük | Servo Kanalı (Örnek) |
|---|---|---|---|
| **Mavi Hedef** | `4 × 4 m` | **Kırmızı Yük** | `SERVO 9` |
| **Kırmızı Hedef** | `2 × 2 m` | **Mavi Yük** | `SERVO 10` |

### Sabit Kanat İleri Bırakma (Balistik) Hesabı
Sabit kanatlı İHA hedef üzerinde duramadığı için yük, hedefe ulaşmadan önce bırakılır:
- Düşüş süresi: $t = \sqrt{\frac{2h}{g}}$ *(h: Cube Orange `relative_alt`)*
- İleri sürüklenme mesafesi: $d = v_g \cdot t$ *(v_g: Cube Orange `groundspeed`)*
- Kamera yatay/dikey FOV ve `pitch`/`roll` açıları hesaba katılarak hedefin yere izdüşümü ve bırakma penceresi (`drop_window`) belirlenir.
- Yanlış pozitifleri önlemek için **ardışık N kare doğrulama** (ör. 3–5 kare üst üste tespit) uygulanır.

---

## 4. Canlı Görüntü Aktarımı ve Çift Katmanlı Yer Kontrol İstasyonu (GCS)

1. **Test / Geliştirme Akışı – HTTP MJPEG (`http://<rpi-ip>:8080/video`):**
   - Sıfır kurulum; masada veya saha kalibrasyonunda tarayıcıdan, Python GCS'ten ve **Mission Planner HUD** (*Sağ Tık → Video → Set MJPEG Source*) üzerinden anında izlenebilir.
2. **Uçuş Akışı – UDP H.264 (GStreamer / FFmpeg):**
   - Düşük gecikmeli ve düşük bant genişlikli; **Mission Planner** ve **QGroundControl** HUD içine doğrudan gömülebilir.
3. **Katman A – Özelleştirilmiş Mission Planner (C# Plugin + Fork Seçeneği, `mp_plugin/`):**
   - Mission Planner açık kaynak (`ArduPilot/MissionPlanner`, C# / .NET WinForms) altyapısı üzerine **TeknoCeri özel C# eklentisi (`.dll`)** ve istenirse marka/tema özelleştirmeli fork.
   - `FlightData` ekranına gömülü canlı kamera akışı, Görev 2 hedef/yük durumu ve tek tıkla güvenli servo test paneli.
4. **Katman B – Özel Python GCS Arayüzü (`gcs/gcs_app.py`):**
   - Mission Planner ile **aynı anda** MAVLink üzerinden çalışan, %100 takıma özel modern Python arayüzü.
   - Canlı video akışı + HUD bindirmesi (kırmızı/mavi hedef kutuları, `dx/dy`, FPS), telemetri paneli (GPS, irtifa, groundspeed, airspeed, roll/pitch/yaw, uçuş modu, batarya), Yük 1 / Yük 2 durumu ve kayıt kontrolleri.
5. **Performans & Güvenlik Kuralı:**
   - Video yayını **ayrı non-blocking thread** içinde çalışır ve kare düşürme (frame-drop) uygular; ağ yavaşlasa bile hedef tespiti ve yük bırakma döngüsü **asla kilitlenmez**.
   - Eş zamanlı yerel SD kart kaydı tutulur (TEKNOFEST kanıt videosu ve uçuş sonrası analiz için).

---

## 5. Geliştirme Yol Haritası (4 Faz)

> **Not:** Görev mantığı (balistik + durum makinesi) ile saha araçları ve güvenilirlik modülleri **Faz 3** altında birleştirilmiştir.

### Faz 1 – Modüler Çekirdek, Çift Renk Tespit ve Canlı Yayın Temeli
- [ ] Proje klasör yapısının ve `config/mission_config.yaml` yapılandırmasının kurulması
- [ ] `src/camera.py`: Picamera2 `RGB888` renk sırası düzeltmesi, OpenCV USB fallback, headless (SSH/ekransız) çalışma, yerel video kayıt
- [ ] `src/detector.py`: Kırmızı (`2×2 m`) ve Mavi (`4×4 m`) hedef tespiti, morfolojik gürültü filtresi, alan/şekil oran kontrolü ve opsiyonel **YOLO-NCNN** arayüzü
- [ ] `src/streamer.py`: Non-blocking **HTTP MJPEG** + **UDP H.264** yayın modülü ve HUD overlay
- [ ] Sentetik görüntü ve webcam ile PC'de doğrulama

### Faz 2 – Cube Orange MAVLink Köprüsü, SITL Simülasyonu, Python GCS ve Mission Planner Özelleştirme
- [ ] `src/mavlink_bridge.py`: `pymavlink` bağlantısı, heartbeat izleme, GPS / irtifa / groundspeed / attitude / mod okuma ve `DO_SET_SERVO` tetikleme
- [ ] **ArduPlane SITL + Mission Planner** ile bilgisayarda uçuş simülasyonu testi
- [ ] `gcs/gcs_app.py`: Yerdeki bilgisayar için özel **Python GCS arayüzü** (canlı video + telemetri + hedef/yük paneli)
- [ ] `mp_plugin/`: Mission Planner için **özel TeknoCeri C# eklentisi** (canlı kamera + Görev 2 paneli) ve istenirse fork/markalama rehberi
- [ ] HTTP MJPEG & UDP H.264 akışlarının Mission Planner HUD içinde doğrulanması

### Faz 3 – Görev Durum Makinesi, Balistik Bırakma ve Saha Araçları (Birleşik Faz)
- [ ] `src/drop_calculator.py`: İrtifa, yer hızı, roll/pitch ve kamera FOV'a göre balistik bırakma zamanı/mesafesi hesabı
- [ ] `src/main.py`: Görev 2 durum makinesi (`BEKLEME → ARAMA → HEDEF_DOĞRULAMA → BIRAKMA_PENCERESİ → SERVO_TETİK → TAMAMLANDI`), çift yük kilit/çakışma koruması
- [ ] `tools/hsv_calibrator.py`: Saha güneş/gölge koşullarına göre canlı kırmızı/mavi HSV kalibrasyon ve YAML kaydetme aracı
- [ ] `src/logger.py`: Zaman damgalı CSV telemetri + hedef tespit + kare kaydı
- [ ] Raspberry Pi `systemd` servisi (güç verildiğinde otomatik başlatma ve çökme durumunda yeniden başlatma)

### Faz 4 – Gerçek Donanım Entegrasyonu, PSR ve Saha Testleri
- [ ] Cube Orange `TELEM2` ↔ Raspberry Pi gerçek UART ve masada servo tetikleme testi
- [ ] Elde kamera + GPS yürüyüş testi (gerçek hedef kartonlarıyla tespit + video akışı + GCS testi)
- [ ] **Görev 1** otonom kalkış–rota–iniş uçuşları (Cube Orange `AUTO`)
- [ ] **Görev 2** test uçuşları ve balistik bırakma ince ayarı
- [ ] **TEKNOFEST PSR** (Proje Sunum Raporu) diyagramları ve **Hazırlık / Görev Videosu** teslimi

---

## 6. Hedef Proje Klasör Yapısı

```text
TeknoCeri-RPi-IHA/
├── PROJE_PLANI.md              # Bu plan dokümanı
├── README.md                   # Kurulum ve çalıştırma kılavuzu
├── requirements.txt            # RPi + GCS Python bağımlılıkları
├── config/
│   └── mission_config.yaml     # Kamera, HSV/YOLO, servo PWM, yayın ve balistik ayarlar
├── src/                        # Raspberry Pi (İHA üzeri) yazılımı
│   ├── main.py                 # Ana görev yöneticisi (State Machine)
│   ├── camera.py               # Picamera2 + OpenCV + SD video kayıt
│   ├── detector.py             # Kırmızı & Mavi hedef tespiti (+ opsiyonel YOLO-NCNN)
│   ├── streamer.py             # HTTP MJPEG + UDP H.264 (non-blocking) + HUD
│   ├── mavlink_bridge.py       # Cube Orange MAVLink 2 telemetri & servo kontrolü
│   ├── drop_calculator.py      # Sabit kanat balistik bırakma hesabı
│   └── logger.py               # CSV telemetri ve olay loglayıcı
├── gcs/                        # Yer Kontrol İstasyonu (PC) uygulaması
│   └── gcs_app.py              # Canlı video + telemetri + yük/hedef takip ekranı
└── tools/                      # Saha ve geliştirme araçları
    ├── hsv_calibrator.py       # Canlı kırmızı/mavi HSV kalibrasyon aracı
    └── sitl_mock_test.py       # Cube Orange olmadan SITL / sahte telemetri testi
```
