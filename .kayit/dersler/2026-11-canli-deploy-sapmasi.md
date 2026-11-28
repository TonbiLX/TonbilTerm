# Ders: canlı container ≠ imaj ≠ repo (2026-11-25)
- Olay: Mayıs düzeltmeleri canlı container'a `docker cp` ile yamalanmıştı; imaj Nisan'dan. İlk `--force-recreate` → `ImportError`, ~20 dk API yok, kombi kararsız.
- Olay 2: kod hiç denenmemiş bir yoldan (mosquitto reload) geçince 0600 izin tüm MQTT'yi düşürdü (~4 dk).
- Kural: deploy öncesi `docker run --rm --entrypoint python <imaj> -c 'import app.main'`; sonra canlı `app/` hash'i == repo (31 dosya) doğrula.
- Kural: container'a asla `docker cp` yaması yapma — imaj tek kaynak.
- Olay 3 (28.11): panel volume'u "build çıktısı" sanıp `rm -rf` → içindeki Android APK'ları silindi (yedekten döndü). Kural: üzerine yaz (`cp -a`), silmeden önce içeriği listele.
- Kural: "uzun süredir çalışıyor" bir yolun hiç çalıştırılmadığı anlamına gelebilir (HUP); önce yedekle, sonra tetikle.
