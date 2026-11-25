# TonbilTerm — Operations Runbook

Hızlı kurtarma kılavuzu. Bir sorun yaşandığında bu dokümandan başla.

---

## 1. Acil Durum: Kombi kontrol etmiyor / App "komut kabul etmiyor"

### Belirti
- Android app'ten komut göndermek çalışmıyor
- Kombi kendi kendine açık kalmış / kapalı kalmış
- Cihazlar (combo/sensor) DB'de `is_online = false`

### Hızlı Tanı (1 dakika)

```bash
ssh -p 2323 admin@192.168.1.9
docker ps | grep tonbil
docker inspect tonbil-mosquitto --format '{{.State.Health.Status}}'
docker logs --tail 50 tonbil-mosquitto 2>&1 | grep -i "not authoris\|error"
```

**Eğer log'da "not authorised" varsa** → MQTT auth bozulmuş → Bölüm 2'ye git.

**Eğer log boşsa** → API down olabilir, `docker logs tonbil-api` kontrol et.

---

## 2. MQTT passwd dosyası bozuldu (NULL byte corruption)

### Belirti
```
1778444767: Error: Invalid password hash type for user dev_XXXX, removing entry.
1778444xxx: Client XXX disconnected, not authorised.   (her cihaz için, tekrarlı)
```

### Tanı
```bash
ssh -p 2323 admin@192.168.1.9
sudo head -c 100 /var/lib/docker/volumes/server_mqtt-dynamic/_data/passwd | od -c | head -3
```

İlk satırda `\0 \0 \0 ...` görüyorsan → corruption kesin.

### Recovery (yaklaşık 1 dakika)

**Plan A — Backup'tan restore (tavsiye edilen, OTOMATİK YEDEKLEMEDEN):**

```bash
ssh -p 2323 admin@192.168.1.9

# En son sağlıklı snapshot'ı bul
sudo ls -lt /var/backups/tonbil-mqtt/passwd.* | head -5

# Restore (en son snapshot'ı kullan)
LATEST=$(sudo ls -t /var/backups/tonbil-mqtt/passwd.* | head -1)
echo "Restoring from: $LATEST"

# Backup current (broken) state for forensics
sudo cp -p /var/lib/docker/volumes/server_mqtt-dynamic/_data/passwd \
           /var/lib/docker/volumes/server_mqtt-dynamic/_data/passwd.broken.$(date +%s)

# Restore
sudo cp -p "$LATEST" /var/lib/docker/volumes/server_mqtt-dynamic/_data/passwd
sudo chmod 0700 /var/lib/docker/volumes/server_mqtt-dynamic/_data/passwd
sudo chown 1883:1883 /var/lib/docker/volumes/server_mqtt-dynamic/_data/passwd

# Reload mosquitto (SIGHUP — no downtime)
docker kill --signal=SIGHUP tonbil-mosquitto

# Verify
sleep 5
docker logs --tail 20 tonbil-mosquitto | grep -E "connected|authoris"
```

**Plan B — Manuel rebuild (eğer hiç backup yoksa):**

```bash
# Mosquitto container'a tcpdump kur (geçici)
docker exec --user root tonbil-mosquitto apk add --no-cache tcpdump

# 60 saniye trafik dinle (ESP'lerin MQTT CONNECT paketleri yakalanır, plaintext)
docker exec -d tonbil-mosquitto sh -c "tcpdump -i any -nn -s 0 -w /tmp/mqtt.pcap 'tcp port 1883' &"
sleep 65
docker exec tonbil-mosquitto pkill -INT tcpdump

# strings ile username/password çıkar
docker exec tonbil-mosquitto strings /tmp/mqtt.pcap | grep -E "^(dev_|device_default|api_server|[A-Za-z0-9!@#%&*]{20,})$"
# Çıktıdan: her cihaz için username (örn. dev_combo-8439) ve sonrasındaki uzun string = parola

# Passwd'yi sıfırdan yaz (örnek)
docker exec -i tonbil-mosquitto sh <<EOF
cd /mosquitto/dynamic
cat > passwd.new <<PLAIN
api_server:<API_PAROLASI_ENV'DEN>
dev_sensor-XXXX:<TCPDUMP'TAN>
device_default:tonbil_device_2024
PLAIN
mosquitto_passwd -U passwd.new
mv passwd.new passwd
chmod 0700 passwd
chown mosquitto:mosquitto passwd
EOF

docker restart tonbil-mosquitto
```

API parolası `.env` dosyasında: `cat /home/admin/TermostatOtonom/server/.env | grep MQTT_API_PASSWORD`

### Doğrulama

```bash
# Cihazlar bağlandı mı?
docker logs --since 60s tonbil-mosquitto | grep "New client connected"
# combo-8439, sensor-XXXX hepsinin görünmesi lazım

# Health
docker inspect tonbil-mosquitto --format '{{.State.Health.Status}}'  # healthy

# DB
docker exec tonbil-postgres psql -U tonbil -d tonbil \
  -c "SELECT device_id, is_online FROM devices;"
```

### Sonra

App'ten kombi ON/OFF gönderip test et. Eğer hâlâ takılırsa kombi sigortasını **bir kez** kapat/aç (ESP'nin son retained mesajı okumasını tetikle).

---

## 3. API down (FastAPI çökmüş)

### Belirti
- `curl http://192.168.1.9:8091/api/health` → bağlantı reddediliyor / 502 / 504
- App "sunucuya bağlanamıyor"

### Tanı + Recovery

```bash
ssh -p 2323 admin@192.168.1.9
docker ps -a | grep tonbil-api          # exit code?
docker logs --tail 100 tonbil-api       # stack trace?
docker restart tonbil-api
sleep 8
curl -s http://192.168.1.9:8091/api/health   # {"status":"ok"} bekleniyor
```

Eğer hala patlıyorsa `docker logs` çıktısındaki Python stack trace'i oku — genelde import hatası veya DB bağlantı sorunu.

---

## 4. Kombi açık kaldı / kapatılamıyor (acil)

### Anında güvenlik
1. **Kombi sigortasını kapat** (sigorta kutusunda "Kombi" yazılı olan) — bu en hızlı yöntem
2. Veya kombi cihazı üzerindeki on/off düğmesini kapat

### Sebep bulma
Genelde 3'ten biri:
1. MQTT auth bozuk (Bölüm 2)
2. ESP röleyi son komutta ON tutuyor → MQTT'den OFF gönderilemiyor (Bölüm 2 düzelir)
3. Retained "boiler ON" mesajı var → ESP her bağlandığında alıyor

### Retained mesaj temizleme
```bash
ssh -p 2323 admin@192.168.1.9

# Mevcut retained komut?
docker exec tonbil-mosquitto sh -c '
  mosquitto_sub -h localhost -u api_server -P "$(grep MQTT_API_PASSWORD /home/admin/TermostatOtonom/server/.env | cut -d= -f2)" \
    -t "tonbil/devices/combo-8439/command" -v -W 3 -C 1
'

# Temizle (empty retained mesaj)
docker exec tonbil-mosquitto sh -c '
  mosquitto_pub -h localhost -u api_server -P "$(grep MQTT_API_PASSWORD /home/admin/TermostatOtonom/server/.env | cut -d= -f2)" \
    -t "tonbil/devices/combo-8439/command" -r -n
'
```

---

## 5. ESP cihazı bağlanmıyor (tek cihaz, diğerleri OK)

### Belirti
- Diğer cihazlar `is_online = true`, sadece bir tanesi `false`
- O cihazın IP'sine ping atıyor ama MQTT'ye bağlanmıyor

### Çözüm
1. **ESP'ye fiziksel reset** (cihaz üstünde "RST" düğmesi veya güç kablosu çek-tak)
2. 30 saniye bekle
3. `docker logs --since 60s tonbil-mosquitto | grep <DEVICE_ID>` → yeni bağlantı denemesi görüyor musun?

Hâlâ bağlanmıyorsa:
- Cihazın parolası DB ile tutarsız (provisioning bug'ı kalıntısı)
- WiFiManager portal'a girip yeniden provision et:
  - ESP'yi güçten kes
  - Reset düğmesini basılı tutarken güç ver (10 sn)
  - WiFi listesinde `Tonbil-Setup-XXXX` SSID'sini gör
  - Bağlan → tarayıcıda `192.168.4.1` → WiFi credentials + API URL gir → kaydet

---

## 6. Önleyici bakım

| Görev | Sıklık | Komut |
|---|---|---|
| Disk kullanım kontrol | Haftalık | `df -h` (< %90 olmalı) |
| Backup snapshot kontrolü | Aylık | `ls -lt /var/backups/tonbil-mqtt/ \| head -10` |
| Log dosyaları | Aylık | `docker logs --tail 1000 tonbil-mosquitto > /dev/null` (rotasyon) |
| Cihaz bağlantı oranı | Günlük | API `/api/devices` veya panel dashboard |

---

## 7. Hangi dosya nerede

| İçerik | Pi yolu |
|---|---|
| Aktif compose project | `/home/admin/TermostatOtonom/server/` |
| API kaynak kodu | `/home/admin/TermostatOtonom/server/api/app/` |
| Mosquitto passwd (live) | `/var/lib/docker/volumes/server_mqtt-dynamic/_data/passwd` |
| Mosquitto ACL (live) | `/var/lib/docker/volumes/server_mqtt-dynamic/_data/acl` |
| Mosquitto config | Container içi `/mosquitto/config/mosquitto.conf` |
| Backup snapshots | `/var/backups/tonbil-mqtt/` |
| Otomatik backup scripti | `/home/admin/tonbil-mqtt-backup.sh` (cron her 6 saat) |
| .env (parolalar) | `/home/admin/TermostatOtonom/server/.env` |

---

## 8. Bilinen sorunlar / Gelecek iyileştirmeler

- **SD card boot** — Pi 5 SD card'tan boot ediyor (root FS `/dev/mmcblk0p2`). Power glitch durumunda SD corruption riski. Pi'ye 931GB Samsung SSD takılı ama sadece veri için. Root FS'i SSD'ye taşımak uzun vadede güvenlik.
- **MQTT TLS yok** — broker plain text 1883'te çalışıyor. Local LAN'da parolalar wire'da görünüyor (tcpdump ile yakalanabilir — recovery sırasında bunu kullandık). Pi'ye WireGuard kurulu ama LAN içi trafik şifrelemiyor. İleri aşama: 8883/TLS + ESP firmware BearSSL.
- **`device_default` fallback'i** — combo-8439 ve sensor-E0F9 şu an `device_default:tonbil_device_2024` ile çalışıyor (provisioning yarım kalmış). Çalışıyor ama güvenlik açısından zayıf. Düzgün reprovisioning bu fallback'i kaldırır.
- **mosquitto-go-auth** — passwd dosyası tehlikesini tamamen elemek için Postgres-direct auth plugin'i değerlendirilebilir.

---

## 10. 2026-11-25 eklemeleri: SD salt-okunur, deploy, MCP

**Erişim:** `ssh tonbil-jump` (= 192.168.1.9, `~/.ssh/paperclip_pi`). Yukarıdaki `ssh -p 2323 admin@...` anahtarsız reddedilir.

**SD kart durumu:** `findmnt /` çıktısında `emergency_ro` varsa kök FS salt-okunur (25.11'den beri). `/home`, `/etc` yazılamaz; Docker verisi
USB'de (`/srv/dev-disk-by-uuid-581936e4-.../docker-data`) güvende. Reboot riskli. SD'yi uzun okuyan iş (rsync /home) sshd'yi kilitleyebilir.

**Belirti: tüm MQTT istemcileri "not authorised" + mosquitto logunda `Unable to open pwfile`** → passwd/acl izni (API 0600 yazmıştı, 25.11 düzeltildi):
```bash
V=$(docker volume inspect server_mqtt-dynamic -f '{{.Mountpoint}}')
sudo chmod 0644 $V/passwd $V/acl && docker kill --signal=HUP tonbil-mosquitto
```

**API deploy (SD salt-okunurken):**
```bash
S=/srv/dev-disk-by-uuid-581936e4-b2d8-4308-b2dc-0bc8b123961a/tonbil-build
export DOCKER_CONFIG=$S/dockercfg                     # buildx ~/.docker'a yazamaz
# repo server/api/app -> $S/<ad>/app ; Dockerfile: FROM server-api:pre-s1fix, ENV TZ, COPY app /app/app
cd $S/<ad> && docker build -t server-api:yeni .
docker run --rm --entrypoint python server-api:yeni -c 'import app.main'   # import testi ŞART
docker image tag server-api:latest server-api:onceki && docker image tag server-api:yeni server-api:latest
cd ~/TermostatOtonom/server && docker compose up -d --no-build --no-deps --force-recreate api
```
Geri dönüş: `docker image tag server-api:onceki server-api:latest` + aynı `compose up`. Container'a `docker cp` ile YAMA YAPMA
(recreate'te kaybolur — 25.11'de 20 dk kesinti).

**Yeni cihaz ekleme (25.11'den beri kayıt KAPALI):** cihaz `POST /api/provisioning/register` çağırınca `403 PROVISIONING_CLOSED` alır
ve ortak hesap artık olmadığı için MQTT'ye de bağlanamaz. Kurulumdan hemen önce admin olarak pencere aç (1–30 dk):
```bash
# panelde admin oturumu açıkken tarayıcı konsolundan ya da curl + admin çerezi ile:
curl -X POST https://temp.tonbilx.com/api/provisioning/window -H 'Content-Type: application/json'      -b 'tonbil_token=<admin-cerez>' -d '{"minutes":10}'
# acil (sunucuda): docker exec tonbil-redis redis-cli SET provisioning:window ops EX 600
```
Cihaz kayıt olduktan sonra mosquitto yeni şifreyi kendisi YÜKLEMEZ (S6): `docker kill --signal=HUP tonbil-mosquitto`.
Mevcut cihaz şifresini sıfırlamak için: `DELETE /api/provisioning/devices/<id>` (admin), ardından pencere + HUP. Combo 5 dk, sensör 30 sn'de bir yeniden dener.
**`device_default` ortak hesabı 25.11'de broker'dan KALDIRILDI** — firmware'deki sabit yedek kimlik artık işe yaramaz (bilerek).

**MCP (`POST /api/mcp`, YAPO robotu):** anahtar oluştur/döndür `docker exec tonbil-api python -m app.mcp_server anahtar-olustur yapo`
(anahtar bir kez yazdırılır → robot `.env` `ROBOT_TERMOSTAT_MCP_ANAHTAR`), iptal `... anahtar-iptal yapo` (restart gerekmez).
MCP ile yapılan değişiklikler: `audit_log` `action LIKE 'mcp.%'`.

## 9. İletişim / Eskalasyon

Sistemde anormal davranış: önce bu dokümanı baştan oku. 5 dakikada düzelmiyorsa kombi sigortasını kapat ve mesai sonrası bekle.
