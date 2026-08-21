# FIX 2026-08-22 — Android login: 301 redirect POST'u kırıyordu

| Alan | İçerik |
|---|---|
| **Kusur** | Girişte `NoTransformationFoundException ... but was SourceByteReadChannel`; `301 Moved Permanently` + `ContentType: text/html` |
| **Kök neden** | App base URL `http://`; nginx HTTP→HTTPS 301+HSTS veriyor. Ktor `HttpRedirect` varsayılanı `checkHttpMethod=true` → redirect'i yalnız GET/HEAD izler, POST 301'in HTML gövdesini alır |
| **Neden görülmedi** | `discoverServer()` `/health`'e **GET** atıyor; GET redirect'i izlenip 200 döndüğü için `http://` URL'i sağlıklı sanılıp DataStore'a yazılıyordu |
| **Düzeltme** | (1) `SERVER_URLS`+`DEFAULT_BASE_URL` → `https://` · (2) `install(HttpRedirect){checkHttpMethod=false}` · (3) `normalizeServerUrl()` ile DataStore `server_url` http→https migration · (4) NSC'den cleartext izni kaldırıldı |
| **KİLİT** | `network_security_config.xml`'de `temp.tonbilx.com` cleartext izni **yok**. Biri `http://`'ye dönerse Android isteği sessizce redirect'e düşürmek yerine **açıkça** reddeder. Ayrıca APK denetimi: dex'te `http://temp.tonbilx.com` bulunmamalı |
| **Kanıt** | `compileDebugKotlin` + `assembleDebug` PASS; dex grep → yalnız `https://`; `curl https://.../health` → 200 JSON |
| **Kalan** | Gerçek cihazda login testi YAPILMADI. API alanı `email` (`username` değil) — ekranda `admin` yazılmıştı |
