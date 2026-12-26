# Mission Planner Özelleştirme ve Kamera Entegrasyonu Rehberi

Bu klasör, **Mission Planner**'ı TeknoCeri takımına göre özelleştirmek için iki yolu bir arada sunar.

---

## Yol A: Hazır C# Eklenti (En Hızlı — Visual Studio Gerektirmez)

Mission Planner, `plugins/` klasörüne atılan `.cs` dosyalarını açılışta otomatik olarak derleyip yükler.

1. [TeknoCeriPlugin.cs](TeknoCeriPlugin.cs) dosyasını şu klasöre kopyalayın:
   ```text
   C:\Program Files (x86)\Mission Planner\plugins\
   ```
2. Mission Planner'ı yeniden başlatın.
3. **Flight Data (Uçuş Verileri)** haritasına **sağ tıklayın** → **`TeknoCeri Gorev 2 & Kamera Paneli`** seçeneğini açın.

### Canlı Kamerayı Doğrudan Mission Planner HUD İçine Gömme
1. Raspberry Pi'da `python3 src/phase1_demo.py --headless` çalışsın.
2. Mission Planner'da yapay ufuk (**HUD**) ekranına **sağ tıklayın**:
   - **MJPEG için (sıfır kurulum):** `Video → Set MJPEG Source` → `http://<rpi-ip>:8080/video`
   - **UDP H.264 için (düşük gecikme):** `Video → Set GStreamer Source` →
     ```text
     udpsrc port=5600 ! tsdemux ! h264parse ! avdec_h264 ! videoconvert ! video/x-raw,format=BGRA ! appsink name=outsink
     ```

---

## Yol B: Mission Planner Kaynak Kodunu Fork'layıp Tam Arayüz Değiştirme

Takım, Mission Planner'ın logosunu, tema renklerini, üst menülerini ve `FlightData` yerleşimini tamamen değiştirmek isterse:

1. **Gereksinim:** Windows'ta **Visual Studio 2022 Community** + `.NET desktop development` iş yükü.
2. **Kaynak Kodu Çekme:**
   ```bash
   git clone --recurse-submodules https://github.com/ArduPilot/MissionPlanner.git
   ```
3. `MissionPlanner.sln` dosyasını Visual Studio ile açıp özelleştireceğiniz ana dosyalar:
   - `MainV2.cs` / `MainV2.Designer.cs` → Ana pencere başlığı, logo, üst sekme çubuğu
   - `GCSViews/FlightData.cs` → Uçuş ekranı, HUD, sağ/alt paneller, canlı kamera kutusu
   - `ExtLibs/Utilities/ThemeManager.cs` → TeknoCeri renk teması
4. **Önemli Tavsiye:** Uçuş güvenliği için ArduPlane MAVLink/kalibrasyon çekirdeğine dokunmadan yalnızca görsel katmanı ve TeknoCeri panellerini özelleştirin.
