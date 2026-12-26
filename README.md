# TeknoCeri – TEKNOFEST Uluslararası İHA (Sabit Kanat)

**Cube Orange (ArduPlane)** + **Raspberry Pi 4/5** + **Yer Kontrol İstasyonu (PC)** için modüler İHA görüntü işleme, canlı video yayını ve görev yönetim projesi.

## Dokümanlar
- [PROJE_PLANI.md](PROJE_PLANI.md): Mimari, donanım bağlantıları, ArduPlane parametreleri ve 4 fazlı yol haritası.
- [KURULUM_VE_KAYNAKLAR.md](KURULUM_VE_KAYNAKLAR.md): Kurulan araçların nedenleri, öğrenme kaynakları ve Raspberry Pi AI (YOLO-NCNN) giriş rehberi.

## Hızlı Başlangıç (PC veya Raspberry Pi)

```bash
pip install -r requirements.txt
```

### Faz 1 Canlı Demo Çalıştırma

1. **Webcam (PC) veya CSI Picamera2 (RPi) ile:**
   ```bash
   python src/phase1_demo.py
   ```
   Tarayıcıdan canlı yayını izlemek için: `http://localhost:8080`

2. **Kamera olmadan sentetik hedef simülasyonuyla test:**
   ```bash
   python src/phase1_demo.py --synthetic
   ```

3. **Raspberry Pi üzerinde monitörsüz (SSH / headless) çalıştırma:**
   ```bash
   python src/phase1_demo.py --headless
   ```

4. **YOLO-NCNN (AI) modunu etkinleştirme:**
   `config/mission_config.yaml` içinde `detector.mode: "yolo"` ve `detector.yolo.model_path` ayarını güncelleyin.
