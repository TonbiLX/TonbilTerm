# Kaldığımız yer — TermostatOtonom

_Son güncelleme: 2026-11-25 22:20 · host EMRE_

- **Durum:** Sistem çalışıyor ve sertleştirildi: S1/S2/S3/S5/S8/S10(kısmi)/S13/S14 canlıda; `device_default` ortak MQTT hesabı kaldırıldı, 4 istemci kendi
  kimliğiyle. `/api/mcp` canlı, YAPO (0.8.20.0) sesle kullanıyor. **⚠ Pi5 SD kartı arızalı + salt-okunur; OS USB'ye TAŞINMAMIŞ** (yalnız docker-data USB'de).
- **Son aktivite:** 2026-11-25 (EMRE) — denetim → hotfix → MCP → güvenlik paketi → cihaz kimlik geçişi. Ayrıntı `gunluk/2026-11-25.md`, künye `fixler/2026-11-25-guvenlik-ve-saglik.md`.
- **Sıradaki adım:**
  1. **SEN:** Pi5 OS'unu USB diske taşıma kararı/zamanı (yeni SD ya da USB boot; yedekler `/srv/.../n3-sd-backup-20261125` + `sd-kurtarma-20261125` EKSİK: /home yarım).
  2. Taşıma sonrası: S7 (Postgres + Influx şifre/token döndür, Influx salt-okunur token), S6 (mosquitto entrypoint reload izleyici), S11/S12 (nginx real_ip, CSP/HSTS), S15 (volume izinleri).
  3. **SEN:** S4 — combo/relay firmware'e OTA şifresi; kombi kartına OTA yüklemesine onay (evde biri varken).
  4. Enerji `runtime_minutes` hep 0 ve `termal_analiz` boş → düzelt (YAPO enerji sorularında yanlış konuşur).
  5. pytest kapısı: S1/S2/S3/ACL/izin için repo içi test (şu an KİLİT YOK).
  6. **SEN:** dal `guvenlik-mcp-2026-11` → main birleştirme + push kararı. Eski iş: `git add --renormalize .` (CRLF), Android APK cihaz testi.
- **Açık konular:** S4 · S7 · S6 · S11/S12 · S15 · S16 (MQTT TLS, AP portal şifresi) · S10 kalanı (token 30 gün, refresh yok, secure=False — Android bağımlı) · Salon ağırlığı 0 bilinçli mi?
- **Git:** dal `guvenlik-mcp-2026-11`, upstream yok — `main`'den 6 commit + origin'den 9 önde (push yok). Çalışma ağacında yalnız eski CRLF gürültüsü (firmware/, panel/) + `screenshot/` ilgisiz dosyalar.
- **Pencere:** temiz — 22:00 doğrulandı: public register 403, `/api/auth/me` 401, 4 MQTT istemcisi kendi kimliğiyle 0 red, ısıtma döngüsü karar veriyor (`relay_now=True`), canlı `app/` == repo (31 dosya), MCP 21/21 + güvenlik 18/18 sandbox.

## Detay nerede
- `gunluk/2026-11-25.md` (Oturum 1 + 2) · `fixler/2026-11-25-guvenlik-ve-saglik.md` · `dersler/2026-11-canli-deploy-sapmasi.md` · `docs/RUNBOOK.md` §10 (deploy, pencere, HUP, MCP anahtar)
- Önceki durum (2026-08-22): `gunluk/2026-08-22.md`
