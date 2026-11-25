# 2026-11-25 — Güvenlik + sağlık düzeltmeleri (tonbil-api, mosquitto)

| Kusur | Kök neden | Düzeltme | KİLİT |
|---|---|---|---|
| S1: kimliksiz cihaz kaydıyla admin olunuyordu | Cihaz ve kullanıcı JWT'si aynı secret; `get_current_user` `int(sub)` → `"001"`=1 | `verify_user_payload`: `scope`'lu / kanonik olmayan `sub` red (HTTP + WS) | sandbox testi (`sec_test.py` S1 regresyon) — repo'da test YOK → **KİLİT YOK (pytest kur)** |
| S2: herkes MQTT kimliği alabiliyordu | Provision key opsiyonel + kodda sabit varsayılan | Kayıt varsayılan kapalı; admin penceresi (Redis TTL) | sandbox; canlı public register = 403 — **KİLİT YOK** |
| S3: sahte telemetri kombiyi sürüyordu; 2 cihaz repo'da şifresi açık ortak `device_default` ile bağlıydı | Atanmamış cihaz ağırlık 1.0; cihazlar 409'da takılıp yedek kimlikte kalmış | Karar yalnız odaya atanmış + 0–45 °C; iki cihaz yeniden kayıt → kendi kimliği; `device_default` broker'dan silindi | broker'da kullanıcı yok = yapısal kilit |
| 2. `sensor-*` cihaz kayıt olamıyor (877 hata/48 sa) | `devices.device_token` UNIQUE'e JWT'nin ilk 50 krk (aynı tip cihazda aynı) | SHA-256 sakla | KİLİT YOK |
| Mosquitto reload'da tüm istemciler red | API passwd/acl'yi 0600 yazıyordu (mosquitto uid 1883 okuyamaz) | `BROKER_FILE_MODE=0o644` | KİLİT YOK (izin testi yok) |
| Recreate sonrası API crash-loop (20 dk) | Canlı container'a `docker cp` yaması; imaj eskiydi | İmaj = repo `app/` tamamı; deploy öncesi import testi | RUNBOOK §10 prosedürü (insan adımı) |
| İptal edilen cihazın ACL'i kalıyor, başkasının başlığı siliniyor | `_remove_acl_entry` herhangi bir auto-provisioned başlığı görünce o bloğu işliyordu | `_strip_acl_block` | elle birim testi — **KİLİT YOK** |
| Takvim/enerji 3 sa kayık | container TZ=UTC + naive `datetime.now()` | `TZ=Europe/Istanbul` (imaj + compose) | KİLİT YOK |
| Çift MQTT/çift ısıtma döngüsü | `--workers 2`, aynı client_id | `--workers 1` | Dockerfile |
