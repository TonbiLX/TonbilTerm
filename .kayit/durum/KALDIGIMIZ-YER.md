# Kaldığımız yer — TermostatOtonom

_Son güncelleme: 2026-11-28 03:40 · host EMRE_

- **Durum:** Sistem çalışıyor; MCP (YAPO) sağlıklı ve artık panelde görünüyor (Ayarlar → "YAPO / MCP Baglantisi", admin). **⚠ Pi5 SD kartı yine
  okuma hatası veriyor (27.11'den beri, kök emergency_ro); OS hâlâ SD'de** — reboot'ta açılmayabilir. Docker verisi USB'de.
- **Son aktivite:** 2026-11-28 (EMRE) — sensör/ısıtma/MCP analizi, `/api/mcp/durum` + panel kartı canlıya. Ayrıntı `gunluk/2026-11-28.md`.
- **Sıradaki adım:**
  1. **SEN:** Pi5 OS'unu USB diske taşıma — artık acil (SD her ~30 sn I/O hatası).
  2. Isıtma stratejisi: yatak odası 21.0'da kalırken ağırlıklı ort 22.3 → kombi 32 sa yanmadı. **SEN:** `coldest_room` mu, yatak ağırlığı↑ mı?
  3. Eval log satırı efektif sıcaklığı bassın; oda ağırlığı değişikliğini audit'le; röle yinelenen Influx yazımı.
  4. E0F9 (Salon) nem=0 sensörü incele; bayat combo-0D95 kaydını temizle; enerji `runtime_minutes`=0.
  5. Taşıma sonrası: S7, S6, S11/S12, S15; **SEN:** S4 (OTA şifresi, kombi kartı flash onayı).
  6. **SEN:** dal push'landı — `main`'e birleştirme kararı (PR: github.com/TonbiLX/TonbilTerm/pull/new/guvenlik-mcp-2026-11).
- **Açık konular:** S4 · S6 · S7 · S11/S12 · S15 · S16 · S10 kalanı · panel kartı görsel doğrulanmadı · MCP sayaçları bellek içi (restart'ta sıfır).
- **Git:** dal `guvenlik-mcp-2026-11` origin'e push'landı (28.11, senkron 0/0); `main`'e henüz birleşmedi. 28.11 değişiklikleri commit edildi; çalışma ağacında yalnız eski CRLF gürültüsü + `screenshot/` ilgisiz dosyalar + `panel/tsconfig.tsbuildinfo`.
- **Pencere:** temiz — 03:20: `/api/health` 200, `/api/mcp/durum` anonim 401 / admin state=aktif, MQTT 0 red, ısıtma eval çalışıyor, `/settings` yeni chunk'ı sunuyor, APK'lar 206.

## Detay nerede
- `gunluk/2026-11-28.md` · `fixler/2026-11-28-panel-ve-mcp.md` · `dersler/2026-11-canli-deploy-sapmasi.md` (Olay 3)
- Önceki: `gunluk/2026-11-25.md` · `fixler/2026-11-25-guvenlik-ve-saglik.md` · `docs/RUNBOOK.md` §10
