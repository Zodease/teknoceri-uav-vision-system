# Kurulum Rehberi, Öğrenme Kaynakları ve Raspberry Pi AI Giriş

Bu doküman, **TeknoCeri Sabit Kanat İHA** projesinde kurduğumuz her yazılımın/kütüphanenin **neden gerekli olduğunu**, nasıl kullanıldığını ve bunları derinlemesine öğrenmek için **en iyi ücretsiz kaynakları** bir araya getirir.

---

## 1. Neyi Neden Kuruyoruz?

### A) Python Kütüphaneleri (Hem PC Hem Raspberry Pi)

| Paket | Neden Kuruyoruz? | Projede Nerede Kullanılıyor? |
|---|---|---|
| **OpenCV (`opencv-python`)** | Kameradan görüntü almak, BGR→HSV renk dönüşümü yapmak, morfolojik filtrelerle gürültüyü temizlemek, kontur/kutu bulmak ve HUD (nişangah, FPS, `dx/dy`) çizmek için. | `src/camera.py`, `src/detector.py`, `src/streamer.py` |
| **NumPy (`numpy`)** | OpenCV görüntüleri aslında 3 boyutlu NumPy matrisleridir. Maske birleştirme, matris/vektör hesapları ve balistik formüller için temel kütüphane. | Tüm modüller |
| **PyYAML (`pyyaml`)** | HSV renk eşikleri, kamera çözünürlüğü, servo PWM değerleri, yayın portu gibi ayarları koda gömmeden tek bir okunabilir ayar dosyasından (`config/mission_config.yaml`) yönetmek için. Sahada kod değiştirmeden ayar güncellenir. | `config/mission_config.yaml` |
| **PyMAVLink (`pymavlink`)** | Raspberry Pi ile **Cube Orange (ArduPlane)** arasındaki ortak dil olan **MAVLink 2** protokolünü konuşmak için. GPS, irtifa, hız, roll/pitch, uçuş modu okur ve yük bırakma servolarına `DO_SET_SERVO` komutu gönderir. | `src/mavlink_bridge.py` (Faz 2) |
| **Tkinter (Python yerleşik)** | Yerdeki bilgisayarda ekstra ağır kurulum gerektirmeden kendi **Python GCS (Yer Kontrol İstasyonu)** arayüzümüzü yapmak için. | `gcs/gcs_app.py` (Faz 2) |
| **Ultralytics (`ultralytics`)** *(Opsiyonel – AI)* | Klasik renk tespitinin güneş/gölge altında zorlandığı durumlarda **YOLO (YOLOv8n / YOLO11n)** yapay zekâ modelini eğitip Raspberry Pi'da yüksek hızda (**NCNN**) çalıştırmak için. | `src/detector.py` (`YOLONCNNDetector`) |

### B) Masaüstü & Sistem Araçları

| Araç | Neden Kuruyoruz? | Ne Zaman Lazım? |
|---|---|---|
| **Mission Planner** *(Windows)* | Cube Orange'a ArduPlane yazılımı yüklemek, sensör/RC/servo kalibrasyonu yapmak, Görev 1 otonom rotasını çizmek ve **gerçek uçak olmadan bilgisayarda ArduPlane SITL uçuş simülasyonu** çalıştırmak için. | Faz 2 (Simülasyon) ve Saha |
| **QGroundControl** *(Windows – Opsiyonel)* | Alternatif modern yer istasyonu; özellikle Raspberry Pi'dan gelen **UDP H.264 canlı videoyu** harita/HUD üstünde tek ayarla göstermek için çok kullanışlıdır. | Faz 2 ve Saha |
| **FFmpeg** veya **GStreamer** | Raspberry Pi'dan (veya testte PC'den) düşük gecikmeli **UDP H.264** video akışı basmak için. *(HTTP MJPEG test yayını için gerekmez.)* | Faz 1–2 (UDP video testi) |
| **Git** | Kod geçmişini takip etmek, hatalı değişiklikten geri dönmek ve takım içi paylaşım yapmak için. | Sürekli |
| **Raspberry Pi Imager** | Raspberry Pi SD kartına **Raspberry Pi OS Bookworm (64-bit)** kurmak, ilk açılışta SSH ve Wi-Fi ayarlarını hazır etmek için. | RPi Kurulumu |

---

## 2. Raspberry Pi'da Yapay Zekâ (Edge AI) Giriş

Raspberry Pi'da GPU olmadığı için (Pi 4 / Pi 5 CPU üzerinde çalışır) bilgisayar için eğitilen büyük modeller yavaş kalır. İHA üzerinde gerçek zamanlı (15–30+ FPS) AI çalıştırmanın 3 altın kuralı vardır:

1. **Hafif Model Seçimi:** `yolov8n` veya `yolo11n` (*nano* modeller) kullanın.
2. **NCNN Formatına Dönüştürme (En Kritik Adım):** PyTorch `.pt` modeli Pi CPU'sunda 2–4 FPS verirken, **NCNN** formatına çevrildiğinde Pi 4'te ~10–15 FPS, Pi 5'te **20–35 FPS** hızına çıkar:
   ```python
   from ultralytics import YOLO
   model = YOLO("best.pt")
   model.export(format="ncnn", imgsz=320)  # -> best_ncnn_model/ klasörü oluşur
   ```
3. **Hibrit (Akıllı) Yaklaşım — TEKNOFEST İçin En Sağlam Yöntem:**
   - **Aşama 1 (Hızlı & Garanti):** Önce morfolojik filtreli **HSV + alan/şekil doğrulama** çalışsın (0 gecikme, 30+ FPS, eğitim verisi gerektirmez).
   - **Aşama 2 (Yapay Zekâ Desteği):** Sahada farklı ışık/gölge/açılardan kırmızı (`2×2 m`) ve mavi (`4×4 m`) hedef fotoğrafları toplayıp **Roboflow** ile etiketleyin, **Google Colab**'da ücretsiz GPU ile `yolo11n` eğitin, `ncnn` olarak dışa aktarın ve `config/mission_config.yaml` içinde `detector.mode: "yolo"` yapıp doğrudan çalıştırın!
   - **İleri Seviye Donanım (İsteğe Bağlı):** Raspberry Pi 5 için **Raspberry Pi AI HAT+ (Hailo-8L / Hailo-8)** takılırsa 640×640 çözünürlükte 30+ FPS çok rahat alınır.

---

## 3. Çalışabileceğin En İyi Ücretsiz Kaynaklar

### ArduPilot / Cube Orange / Sabit Kanat (ArduPlane)
- **ArduPlane Resmi Dokümantasyonu (İlk Başvuru Kaynağı):** https://ardupilot.org/plane/
- **Cube Orange & Companion Computer (Raspberry Pi) Bağlantısı:** https://ardupilot.org/dev/docs/raspberry-pi-via-mavlink.html
- **Mission Planner Kurulum ve SITL Simülasyonu:** https://ardupilot.org/planner/docs/mission-planner-simulation.html
- **PyMAVLink Resmi Örnekler (Telemetri & Komut Gönderme):** https://www.ardusub.com/developers/pymavlink.html

### OpenCV & Bilgisayarlı Görü (Görüntü İşleme)
- **OpenCV Resmi Python Eğitimleri (HSV, Kontur, Morfoloji):** https://docs.opencv.org/4.x/d6/d00/tutorial_py_root.html
- **PyImageSearch (Uygulamalı OpenCV & Nesne Takibi):** https://pyimagesearch.com/

### Raspberry Pi AI & YOLO (NCNN)
- **Ultralytics Resmi Raspberry Pi + NCNN Rehberi:** https://docs.ultralytics.com/guides/raspberry-pi/
- **Roboflow (Veri Seti Etiketleme & Özel YOLO Eğitimi):** https://roboflow.com/
- **Google Colab (Ücretsiz GPU ile YOLO Eğitimi):** https://colab.research.google.com/
- **Picamera2 Resmi El Kitabı (PDF/GitHub):** https://github.com/raspberrypi/picamera2

### Video Yayını & Mission Planner Özelleştirme (GCS / HUD)
- **Mission Planner Açık Kaynak Deposu (C# / .NET):** https://github.com/ArduPilot/MissionPlanner
- **Mission Planner Eklenti (Plugin) Geliştirme Rehberi:** https://ardupilot.org/planner/docs/mission-planner-plugins.html
- **Mission Planner Canlı Video (MJPEG / GStreamer HUD):** https://ardupilot.org/planner/docs/mission-planner-video.html
- **QGroundControl Video Streaming Rehberi (UDP H.264):** https://docs.qgroundcontrol.com/master/en/qgc-user-guide/settings_view/general.html#video

---

## 4. Önerilen 1 Haftalık Hızlı Çalışma Planı

1. **Gün 1–2 (OpenCV Temelleri):** HSV renk uzayı, `inRange`, morfolojik açma/kapama (`morphologyEx`), `findContours` mantığını [src/detector.py](src/detector.py) üzerinde deneyerek öğren.
2. **Gün 3–4 (ArduPlane & SITL):** Windows'a **Mission Planner** kur, `Simulation → Plane` ile sanal sabit kanat uçağı havalandır ve `pymavlink` ile GPS/irtifa/hız oku.
3. **Gün 5 (Video Yayını & GCS):** `phase1_demo.py` ile HTTP MJPEG akışını tarayıcıdan izle; `ffmpeg` kurup UDP H.264 akışını QGroundControl / Mission Planner'da dene.
4. **Gün 6–7 (Raspberry Pi AI Giriş):** Google Colab'da küçük bir kırmızı/mavi hedef veri setiyle `yolo11n` eğitip `ncnn` formatına çevirme denemesi yap.
