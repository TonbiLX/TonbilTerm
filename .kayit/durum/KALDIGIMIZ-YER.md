# Kaldığımız yer — TermostatOtonom

_Son güncelleme: 2026-11-25 · host EMRE_

- **Durum:** Sistem çalışıyor; S1 kritik açık kapatıldı, `/api/mcp` canlı (YAPO bağlı, robot deploy'u bekliyor). **Pi5 SD kartı arızalı ve salt-okunur**
  (OS taşınmamış; docker-data USB'de) — reboot'ta açılmayabilir.
- **Son aktivite:** 2026-11-25 — denetim, hotfix, MCP, sensör kayıt döngüsü, TZ. Ayrıntı `gunluk/2026-11-25.md`.
- **Sıradaki adım:** (1) Pi5 OS'unu USB diske taşı (yeni SD/SSD + n3/sd-kurtarma yedekleri). (2) S2/S3/S4/S7. (3) Enerji runtime=0 ve termal analiz hatası.
  (4) Değişiklikleri commit et (+ eski `git add --renormalize .` işi).
- **Açık konular:** S2 provisioning anahtarı · S3 sahte telemetri · S4 OTA şifresiz · S7 varsayılan DB şifreleri · S6/S8/S10/S11/S12 · Android APK cihaz testi (08-22'den).

---

## Önceki (2026-08-22)

- **Durum:** Android login bugu (HTTPS/301) kod tarafında çözüldü ve build PASS; gerçek cihaz
  doğrulaması bekliyor. Nextcloud'un sildiği 140 dosya geri yüklendi, git/Nextcloud çatışması
  `.gitattributes` ile kalıcı olarak kapatıldı. Proje yapısı knowledge graph'ı üretildi.
- **Son aktivite:** 2026-08-22 — `AppModule.kt` + `TonbilRepository.kt` + `network_security_config.xml`
  düzeltmesi, `output/TonbilTerm-debug-httpsfix.apk` build'i, `.kayit/` sistemi kuruldu,
  `graphify-out/` grafiği (1630 düğüm/3263 kenar).
- **Sıradaki adım:** APK'yı cihaza kur → login'i dene. API alanı `email` (ekranda `admin` yazılmıştı).
  Sonra `git add --renormalize .` + commit.
- **Açık konular:**
  1. APK gerçek cihazda test EDİLMEDİ — asıl doğrulama bu
  2. `git add --renormalize .` bekliyor (~49 dosya; CRLF'li `firmware/flash-scripts/*.sh` bug'ını kapatır)
  3. `TonbilOdaTermostat/.git` BOZUK (HEAD/config/index yok) — onarılmadı
  4. Push edilmemiş commit'ler
  5. `screenshot/app/` içinde ilgisiz 2 dosya (`.xls`, `.torrent`)
- **Git:** 2 commit önde (push bekliyor) · bu oturumun değişiklikleri commit'lenecek · origin'den geride değil
- **Pencere:** ⚠ Android login kırıktı → kod düzeltildi, build PASS, **cihaz testi bekliyor**

## Detay nerede
- Bu oturumun tam kaydı: `.kayit/gunluk/2026-08-22.md`
- Login fix künyesi: `.kayit/fixler/2026-08-22-android-login-https.md`
- Nextcloud/git dersi: `.kayit/dersler/2026-08-nextcloud-git-catismasi.md`
- Proje grafiği: `graphify-out/GRAPH_REPORT.md` (+ `graph.json`, `graph.html`)
