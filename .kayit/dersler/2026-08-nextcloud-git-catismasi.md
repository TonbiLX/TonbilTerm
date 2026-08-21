# DERS — Nextcloud ile git aynı klasörde: satır sonu çatışması

Yaşandı: 2026-08-22, TermostatOtonom (140 dosya "silinmiş" göründü + 51 conflicted copy).

1. `core.autocrlf=true` + Nextcloud'un bayt-bayt sync'i aynı dosyaya iki farklı bakış üretir;
   sonuç: sahte "modified" ve `(conflicted copy ...)` dosyaları.
2. Çözüm satır sonunu **sabitlemek**: `.gitattributes` (`* text=auto eol=lf`, `.bat/.cmd/.ps1 eol=crlf`,
   binary işaretleri) + `core.autocrlf false`.
3. Silinmiş dosyaları geri alırken **`git restore .` KULLANMA** — çalışma ağacındaki gerçek
   değişiklikleri de siler. Doğrusu: `git ls-files --deleted -z | xargs -0 git restore --`.
4. Conflicted copy'leri silmeden önce **tek tek** doğrula: `diff <(tr -d '\r' < kopya) <(tr -d '\r' < asıl)`.
   Boyut farkı tek başına "içerik farklı" demek değildir — 51/51'i yalnız satır sonuyla ayrılıyordu.
5. Satır sonu yalnız kozmetik değil: CRLF'li `*.sh` Linux'ta `bad interpreter: /bin/bash^M` ile patlar.
6. Bu repoların git'i de hasar görebiliyor (`TonbilOdaTermostat/.git` → `HEAD`/`config` kayıp).
   Nextcloud altındaki repo'larda `git fsck` periyodik kontrol etmeye değer.
