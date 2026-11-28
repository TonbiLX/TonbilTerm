# Fixler — 2026-11-28 (panel + MCP görünürlüğü)

| Kusur | Kök neden | Düzeltme | KİLİT |
|---|---|---|---|
| Oda ağırlığı 0 panelde 1.0 görünüyordu | `api.ts` `(raw.weight as number) \|\| 1.0` — 0 falsy | `?? 1.0` | KİLİT YOK (panel testi yok) |
| `api.ts` sonunda 184 NUL bayt | Nextcloud senkron bozulması (tahmin) | baytlar silindi | KİLİT YOK |
| MCP durumu hiçbir yerde görünmüyordu | yalnız erişim logu vardı | `GET /api/mcp/durum` (admin) + Ayarlar kartı | anonim 401 elle doğrulandı; otomatik test YOK |
| Panel deploy'unda APK'lar silindi | volume'u "yalnız build çıktısı" sandım; `rm -rf /h/*` | yedekten geri yükleme; yöntem `cp -a new/. /h/` | memory + ders notu (makine kapısı YOK) |
