# .kayit/ — INDEX

Tek giriş kapısı. Detay kategorilerde yaşar; burada yalnız işaretler durur.

## Durum
- [durum/KALDIGIMIZ-YER.md](durum/KALDIGIMIZ-YER.md) — güncel konum, sıradaki adım, açık konular

## Günlük
- [gunluk/2026-11-28.md](gunluk/2026-11-28.md) — sensör/ısıtma/MCP analizi · `/api/mcp/durum` + panel "YAPO / MCP" kartı canlı · **SD yine I/O hatası** · APK silme olayı (geri yüklendi)
- [gunluk/2026-11-25.md](gunluk/2026-11-25.md) — sağlık+güvenlik denetimi · S1 hotfix · `/api/mcp` (YAPO) · **Pi5 SD salt-okunur** · Oturum 2: S2/S3/S8/S10/S13/S14 canlı, `device_default` kaldırıldı
- [gunluk/2026-08-22.md](gunluk/2026-08-22.md) — Android login HTTPS fix · Nextcloud/git kurtarma (140 dosya) · proje grafiği

## Fixler
- [fixler/2026-11-28-panel-ve-mcp.md](fixler/2026-11-28-panel-ve-mcp.md) — ağırlık `||`→`??`, api.ts NUL bayt, MCP durum ucu, APK silme (KİLİT YOK)
- [fixler/2026-11-25-guvenlik-ve-saglik.md](fixler/2026-11-25-guvenlik-ve-saglik.md) — S1/S2/S3, token prefix, passwd 0600, docker cp, ACL silme, TZ, workers (çoğu KİLİT YOK → pytest kapısı açık)
- [fixler/2026-08-22-android-login-https.md](fixler/2026-08-22-android-login-https.md) — Ktor 301 POST redirect'i izlemiyordu; kilit = NSC'de cleartext izni yok

## Dersler
- [dersler/2026-11-canli-deploy-sapmasi.md](dersler/2026-11-canli-deploy-sapmasi.md) — canlı container ≠ imaj ≠ repo; import testi + hash eşitliği; `docker cp` yasak
- [dersler/2026-08-nextcloud-git-catismasi.md](dersler/2026-08-nextcloud-git-catismasi.md) — satır sonu sabitlenmezse Nextcloud conflicted-copy üretir; `git restore .` kullanma

## Hooklar
- [hooklar/kapilar.md](hooklar/kapilar.md) — makine kapıları envanteri

## Sürüm
- (proje sürüm numarası tutmuyor; 25.11 deploy'ları imaj etiketleriyle: `latest`=sec2 · `sec1` · `mcp` · `s1fix` · `pre-s1fix` — bkz. gunluk/2026-11-25.md)

## Dış artefaktlar
- `graphify-out/GRAPH_REPORT.md` — proje yapısı grafiği (1630 düğüm · 3263 kenar · 123 topluluk)
- `output/TonbilTerm-debug-httpsfix.apk` — HTTPS düzeltmeli debug build (test edilmedi)
