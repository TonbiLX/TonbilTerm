# Makine kapıları — envanter

_Son güncelleme: 2026-08-22_

| Kapı | Komut | Durum | Not |
|---|---|---|---|
| Android derleme | `cd app && ./gradlew :app:compileDebugKotlin` | ✅ PASS | 2026-08-22 doğrulandı |
| Android paketleme | `cd app && ./gradlew :app:assembleDebug` | ✅ PASS | APK `app/app/build/outputs/apk/debug/` |
| APK URL denetimi | dex'te `http://temp.tonbilx.com` aranır | ✅ temiz | Yalnız `https://` bulunmalı (bkz. fixler/2026-08-22) |
| Sunucu sağlık | `curl -s https://temp.tonbilx.com/health` | ✅ 200 JSON | `{"status":"ok","service":"nginx"}` |
| Git bütünlüğü | `git fsck --no-progress` | ✅ temiz | Nextcloud altındaki repo'larda periyodik çalıştır |
| Satır sonu | `.gitattributes` + `core.autocrlf=false` | ⚠ kısmi | `git add --renormalize .` HENÜZ yapılmadı |

## Eksik kapılar (kurulmadı)
- Otomatik test süiti (Android/server) — yok
- CI pipeline — yok
- Pre-commit hook (lint/format/secret-scan) — yok
- Secret tarama (gitleaks/trufflehog) — yok
