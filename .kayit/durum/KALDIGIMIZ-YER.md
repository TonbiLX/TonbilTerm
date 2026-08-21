# Kaldığımız yer — TermostatOtonom

_Son güncelleme: 2026-08-22 · host EMRE_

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
