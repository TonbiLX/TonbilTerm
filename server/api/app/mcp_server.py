"""Termostat MCP sunucusu (Streamable HTTP, stateless, JSON yanit).

YAPO masa robotu (ve diger MCP istemcileri) icin `POST /api/mcp`.

Tasarim:
- Kimlik: `Authorization: Bearer <anahtar>`. Anahtarlar `mcp_api_keys` tablosunda
  yalniz SHA-256 hash olarak durur; iptal = `revoked_at` doldurmak (restart gerekmez).
  JWT_SECRET ile hic ilgisi yok (S1 dersi: tek secret'i farkli token turleriyle paylasma).
- Her anahtar bir servis kullanicisina (role=user, admin DEGIL) baglidir. Araclar mevcut
  REST uclarini ayni surec icinde (ASGI) o kullanici adina cagirir; boylece dogrulama,
  MQTT komutlari, WebSocket yayini ve audit_log tek yerde kalir.
- Yazma araclari: sinirli derece araligi, izinli modlar, dakikalik hiz siniri ve
  `istek_sahibi` alani (audit_log'a yazilir). "Yalniz yetiskin" kurali istemci (YAPO)
  tarafinda uygulanir; sunucu sesi dogrulayamaz, yalniz kaydeder.

Anahtar olusturma (container icinde, anahtar bir kez yazdirilir):
    python -m app.mcp_server anahtar-olustur yapo
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import statistics
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from jose import jwt
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, func, select

from app.config import settings
from app.models.database import AuditLog, Base, User, async_session
from app.models.schemas import ApiResponse
from app.routers.auth import require_admin

logger = logging.getLogger("tonbil.mcp")
router = APIRouter()

SERVER_NAME = "tonbil-termostat"
SERVER_VERSION = "1.0.0"
SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")

# Yazma sinirlari (REST'in kendi sinirlarindan daha dar — sesli komut icin)
MCP_MIN_TARGET = 15.0
MCP_MAX_TARGET = 28.0
# manual_on kasitli olarak YOK: kombiyi suresiz acik birakir. "Simdi isit" = boost (<=120 dk).
MCP_ALLOWED_MODES = ("auto", "schedule", "manual_off")
WRITE_LIMIT = 6            # pencere basina yazma
WRITE_WINDOW_S = 600       # 10 dakika
_write_log: dict[int, deque] = defaultdict(deque)

# Panel "MCP durumu" karti icin surec-ici sayaclar (workers=1; API yeniden baslayinca sifirlanir).
# Okuma araclari audit'e yazilmaz — gorunurluk buradan gelir. Arguman/sir TUTULMAZ.
_STATS_STARTED = datetime.now(timezone.utc)
_stats_tools: dict[str, dict] = defaultdict(lambda: {"calls": 0, "errors": 0, "last_at": None, "last_error": None})
_stats_auth = {"fails": 0, "last_fail_at": None}
_stats_last_call: dict = {"at": None, "tool": None, "key": None}


def _note_call(tool: str, key_name: str, error: str | None) -> None:
    now = datetime.now(timezone.utc)
    s = _stats_tools[tool]
    s["calls"] += 1
    s["last_at"] = now
    if error is not None:
        s["errors"] += 1
        s["last_error"] = error[:200]
    _stats_last_call.update(at=now, tool=tool, key=key_name)


class McpApiKey(Base):
    __tablename__ = "mcp_api_keys"

    id = Column(Integer, primary_key=True)
    name = Column(String(50), unique=True, nullable=False)
    key_hash = Column(String(64), unique=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)


def _hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Arac tanimlari
# ---------------------------------------------------------------------------

_ISTEK_SAHIBI = {
    "type": "string",
    "minLength": 1,
    "maxLength": 50,
    "description": "Komutu veren kisinin adi (robotun tanidigi kisi). Kayit icin zorunlu.",
}

TOOLS: list[dict] = [
    {
        "name": "termostat_durum",
        "description": (
            "Anlik durum: odalarin sicaklik/nemi, hedef derece, mod, kombi (role) acik mi, "
            "boost durumu ve dis hava. Herhangi bir soruda once bunu cagir."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "oda_gecmisi",
        "description": (
            "Sensor gecmisinin ozeti (sicaklik, nem, basinc): her cihaz icin min/ort/maks/son, "
            "basinc egilimi ve seyrek ornek noktalar. Atmosfer/egilim analizi icin."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "aralik": {"type": "string", "enum": ["1h", "6h", "24h", "7d", "30d"], "default": "24h"},
                "oda_id": {"type": "integer", "description": "Bos birakilirsa tum odalar"},
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "hava_tahmini",
        "description": (
            "Dis hava: anlik + 72 saatlik tahminin ozeti (sicaklik araligi, basinc egilimi, "
            "yagis/kar iceren saatler, ruzgar). Basinc dususu yagis habercisidir."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "enerji_ozeti",
        "description": (
            "Kombi calisma suresi, gaz tuketimi (m3) ve maliyet (TL). donem=gunluk icin "
            "gun sayisi (1-90), donem=aylik son 30 gunun ozeti."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "donem": {"type": "string", "enum": ["bugun", "gunluk", "aylik"], "default": "bugun"},
                "gun": {"type": "integer", "minimum": 1, "maximum": 90, "default": 7},
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "termal_analiz",
        "description": (
            "Evin isi kaybi/isinma hizi analizi, verimlilik ve uyarilar; istenirse N saat "
            "sonrasi icin ic sicaklik tahmini."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tahmin_saat": {"type": "number", "minimum": 0.5, "maximum": 24},
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "hedef_derece_ayarla",
        "description": (
            f"Evin hedef sicakligini ayarla ({MCP_MIN_TARGET:g}-{MCP_MAX_TARGET:g} °C). "
            "Tek bir ev geneli hedef vardir (oda bazli degil)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "derece": {"type": "number", "minimum": MCP_MIN_TARGET, "maximum": MCP_MAX_TARGET},
                "istek_sahibi": _ISTEK_SAHIBI,
            },
            "required": ["derece", "istek_sahibi"],
            "additionalProperties": False,
        },
        "annotations": {"destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "mod_ayarla",
        "description": (
            "Calisma modu: auto (hedefe gore otomatik), schedule (haftalik program), "
            "manual_off (kombi kapali). Kombiyi simdi calistirmak icin boost_baslat kullan."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mod": {"type": "string", "enum": list(MCP_ALLOWED_MODES)},
                "istek_sahibi": _ISTEK_SAHIBI,
            },
            "required": ["mod", "istek_sahibi"],
            "additionalProperties": False,
        },
        "annotations": {"destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "boost_baslat",
        "description": "Kombiyi belirli sure (10-120 dk) zorla calistir; sure bitince onceki moda doner.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dakika": {"type": "integer", "minimum": 10, "maximum": 120},
                "istek_sahibi": _ISTEK_SAHIBI,
            },
            "required": ["dakika", "istek_sahibi"],
            "additionalProperties": False,
        },
        "annotations": {"destructiveHint": False},
    },
    {
        "name": "boost_iptal",
        "description": "Aktif boost'u iptal et.",
        "inputSchema": {
            "type": "object",
            "properties": {"istek_sahibi": _ISTEK_SAHIBI},
            "required": ["istek_sahibi"],
            "additionalProperties": False,
        },
        "annotations": {"destructiveHint": False, "idempotentHint": True},
    },
]

_TOOL_NAMES = {t["name"] for t in TOOLS}
_WRITE_TOOLS = {"hedef_derece_ayarla", "mod_ayarla", "boost_baslat", "boost_iptal"}


class ToolError(Exception):
    """Kullaniciya (modele) gosterilecek arac hatasi -> isError: true."""


# ---------------------------------------------------------------------------
# Ic REST cagrilari
# ---------------------------------------------------------------------------


class _Api:
    """Ayni uygulamanin REST uclarini servis kullanicisi adina surec-ici cagirir."""

    def __init__(self, app, user: User):
        token = jwt.encode(
            {
                "sub": str(user.id),
                "email": user.email,
                "exp": datetime.now(timezone.utc) + timedelta(minutes=2),
            },
            settings.jwt_secret,
            algorithm=settings.jwt_algorithm,
        )
        self._client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://mcp.internal",
            cookies={"tonbil_token": token},
            timeout=20.0,
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        await self._client.aclose()

    async def call(self, method: str, path: str, **kw) -> Any:
        r = await self._client.request(method, path, **kw)
        try:
            body = r.json()
        except ValueError:
            body = None
        if r.status_code >= 400:
            detail = body.get("detail") if isinstance(body, dict) else None
            if isinstance(detail, dict):
                detail = detail.get("message") or json.dumps(detail, ensure_ascii=False)
            raise ToolError(f"{path} -> HTTP {r.status_code}: {detail or 'hata'}")
        if isinstance(body, dict) and "success" in body:
            if not body.get("success"):
                raise ToolError(f"{path}: {body.get('error') or 'basarisiz'}")
            return body.get("data")
        return body

    async def safe(self, method: str, path: str, **kw) -> Any:
        """Okuma araclarinda bir parca bozuksa tum yaniti dusurme."""
        try:
            return await self.call(method, path, **kw)
        except Exception as e:  # noqa: BLE001 — kismi sonuc tercih edilir
            return {"hata": str(e)[:200]}


def _num_stats(values: list[float]) -> dict | None:
    vals = [v for v in values if isinstance(v, (int, float))]
    if not vals:
        return None
    return {
        "min": round(min(vals), 1),
        "ort": round(statistics.fmean(vals), 1),
        "maks": round(max(vals), 1),
        "son": round(vals[-1], 1),
    }


def _sample(points: list[dict], n: int = 12) -> list[dict]:
    if len(points) <= n:
        return points
    step = (len(points) - 1) / (n - 1)
    return [points[round(i * step)] for i in range(n)]


# ---------------------------------------------------------------------------
# Arac uygulamalari
# ---------------------------------------------------------------------------


async def _t_termostat_durum(api: _Api, args: dict) -> dict:
    heating = await api.call("GET", "/api/config/heating")
    keep = ("target_temp", "hysteresis", "mode", "strategy", "relay_state", "flow_temp", "updated_at")
    return {
        "isitma": {k: heating.get(k) for k in keep} if isinstance(heating, dict) else heating,
        "boost": await api.safe("GET", "/api/config/boost"),
        "odalar": await api.safe("GET", "/api/rooms"),
        "sensorler": await api.safe("GET", "/api/sensors/current"),
        "dis_hava": await api.safe("GET", "/api/weather/current"),
        "not": "Kombi tek role ile acilir/kapanir; hedef derece ev geneli tektir.",
    }


async def _t_oda_gecmisi(api: _Api, args: dict) -> dict:
    aralik = args.get("aralik", "24h")
    params: dict[str, Any] = {"range": aralik}
    if args.get("oda_id") is not None:
        params["room"] = int(args["oda_id"])
    points = await api.call("GET", "/api/sensors/history", params=params)
    if not isinstance(points, list) or not points:
        return {"aralik": aralik, "nokta_sayisi": 0, "not": "Bu aralikta veri yok"}
    pressures = [p.get("pressure") for p in points if p.get("pressure") is not None]
    trend = None
    if len(pressures) >= 2:
        delta = round(pressures[-1] - pressures[0], 1)
        trend = {
            "degisim_hpa": delta,
            "yorum": "dusuyor (yagis/kotu hava olasi)" if delta <= -2
            else "yukseliyor (acik/kararli hava)" if delta >= 2 else "kararli",
        }
    return {
        "aralik": aralik,
        "nokta_sayisi": len(points),
        "sicaklik": _num_stats([p.get("temperature") for p in points]),
        "nem": _num_stats([p.get("humidity") for p in points]),
        "basinc": _num_stats(pressures),
        "basinc_egilimi": trend,
        "ornekler": _sample(points),
        "not": "Oda filtresi yoksa tum sensorlerin ortalamasi zaman sirasiyla karisik gelebilir.",
    }


async def _t_hava_tahmini(api: _Api, args: dict) -> dict:
    current = await api.safe("GET", "/api/weather/current")
    fc = await api.call("GET", "/api/weather/forecast")
    hourly = (fc or {}).get("hourly", []) if isinstance(fc, dict) else []
    first24 = hourly[:24]
    precip_words = ("yagmur", "yağmur", "kar", "sağanak", "saganak", "çisenti", "cisenti", "dolu", "fırtına", "firtina")
    wet = [h for h in hourly if any(w in str(h.get("description", "")).lower() for w in precip_words)]
    pres = [h.get("pressure") for h in hourly if h.get("pressure") is not None]
    return {
        "sehir": (fc or {}).get("city") if isinstance(fc, dict) else None,
        "anlik": current,
        "ilk_24_saat": {
            "sicaklik": _num_stats([h.get("temperature") for h in first24]),
            "hissedilen": _num_stats([h.get("feels_like") for h in first24]),
            "nem": _num_stats([h.get("humidity") for h in first24]),
            "ruzgar_kmh": _num_stats([h.get("wind_speed") for h in first24]),
        },
        "72_saat_basinc": {
            **(_num_stats(pres) or {}),
            "degisim_hpa": round(pres[-1] - pres[0], 1) if len(pres) >= 2 else None,
        },
        "yagisli_saatler": [{"saat": h.get("time"), "durum": h.get("description")} for h in wet[:12]],
        "ornekler": [
            {k: h.get(k) for k in ("time", "temperature", "description")}
            for h in _sample(hourly, 9)
        ],
    }


async def _t_enerji_ozeti(api: _Api, args: dict) -> Any:
    donem = args.get("donem", "bugun")
    if donem == "gunluk":
        return await api.call("GET", "/api/energy/daily", params={"days": int(args.get("gun", 7))})
    if donem == "aylik":
        return await api.call("GET", "/api/energy/monthly")
    return await api.call("GET", "/api/energy/current")


async def _t_termal_analiz(api: _Api, args: dict) -> dict:
    out = {
        "termal": await api.safe("GET", "/api/energy/thermal-analysis"),
        "verimlilik": await api.safe("GET", "/api/energy/efficiency"),
        "uyarilar": await api.safe("GET", "/api/energy/alerts"),
    }
    if args.get("tahmin_saat") is not None:
        out["tahmin"] = await api.safe(
            "GET", "/api/energy/predict", params={"hours": float(args["tahmin_saat"])}
        )
    return out


async def _t_hedef_derece_ayarla(api: _Api, args: dict) -> dict:
    derece = round(float(args["derece"]) * 2) / 2  # 0.5 adim
    if not MCP_MIN_TARGET <= derece <= MCP_MAX_TARGET:
        raise ToolError(f"Derece {MCP_MIN_TARGET:g}-{MCP_MAX_TARGET:g} arasinda olmali")
    data = await api.call("PUT", "/api/config/heating", json={"target_temp": derece})
    return {"tamam": True, "hedef": derece, "mod": (data or {}).get("mode") if isinstance(data, dict) else None}


async def _t_mod_ayarla(api: _Api, args: dict) -> dict:
    mod = args["mod"]
    if mod not in MCP_ALLOWED_MODES:
        raise ToolError(f"Izinli modlar: {', '.join(MCP_ALLOWED_MODES)}")
    await api.call("PUT", "/api/config/heating", json={"mode": mod})
    return {"tamam": True, "mod": mod}


async def _t_boost_baslat(api: _Api, args: dict) -> Any:
    return await api.call("POST", "/api/config/boost", json={"minutes": int(args["dakika"])})


async def _t_boost_iptal(api: _Api, args: dict) -> Any:
    return await api.call("DELETE", "/api/config/boost")


_IMPL = {
    "termostat_durum": _t_termostat_durum,
    "oda_gecmisi": _t_oda_gecmisi,
    "hava_tahmini": _t_hava_tahmini,
    "enerji_ozeti": _t_enerji_ozeti,
    "termal_analiz": _t_termal_analiz,
    "hedef_derece_ayarla": _t_hedef_derece_ayarla,
    "mod_ayarla": _t_mod_ayarla,
    "boost_baslat": _t_boost_baslat,
    "boost_iptal": _t_boost_iptal,
}


def _validate_args(tool: dict, args: Any) -> dict:
    """Hafif JSON-schema kontrolu (tip/zorunlu/enum/aralik/fazla alan)."""
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise ToolError("arguments bir nesne olmali")
    schema = tool["inputSchema"]
    props = schema.get("properties", {})
    for k in args:
        if k not in props:
            raise ToolError(f"Bilinmeyen alan: {k}")
    for k in schema.get("required", []):
        if args.get(k) in (None, ""):
            raise ToolError(f"Zorunlu alan eksik: {k}")
    for k, v in args.items():
        p = props[k]
        t = p.get("type")
        if t == "integer" and not (isinstance(v, int) and not isinstance(v, bool)):
            raise ToolError(f"{k} tamsayi olmali")
        if t == "number" and not (isinstance(v, (int, float)) and not isinstance(v, bool)):
            raise ToolError(f"{k} sayi olmali")
        if t == "string" and not isinstance(v, str):
            raise ToolError(f"{k} metin olmali")
        if "enum" in p and v not in p["enum"]:
            raise ToolError(f"{k} su degerlerden biri olmali: {', '.join(map(str, p['enum']))}")
        if "minimum" in p and v < p["minimum"]:
            raise ToolError(f"{k} en az {p['minimum']}")
        if "maximum" in p and v > p["maximum"]:
            raise ToolError(f"{k} en fazla {p['maximum']}")
        if t == "string" and len(v) > p.get("maxLength", 10_000):
            raise ToolError(f"{k} cok uzun")
    return args


def _check_write_rate(key_id: int) -> None:
    now = time.monotonic()
    q = _write_log[key_id]
    while q and now - q[0] > WRITE_WINDOW_S:
        q.popleft()
    if len(q) >= WRITE_LIMIT:
        raise ToolError(
            f"Cok sik degisiklik: {WRITE_WINDOW_S // 60} dakikada en fazla {WRITE_LIMIT}. Biraz sonra tekrar dene."
        )
    q.append(now)


# ---------------------------------------------------------------------------
# JSON-RPC / HTTP
# ---------------------------------------------------------------------------


def _rpc_result(id_, result) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def _rpc_error(id_, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


async def _authenticate(request: Request) -> tuple[McpApiKey, User] | None:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return None
    key = auth[7:].strip()
    if len(key) < 32 or len(key) > 200:
        return None
    key_hash = _hash_key(key)
    async with async_session() as session:
        row = (
            await session.execute(select(McpApiKey).where(McpApiKey.key_hash == key_hash))
        ).scalar_one_or_none()
        # sabit-zamanli karsilastirma (hash zaten esit geldi; savunma derinligi)
        if not row or row.revoked_at is not None or not hmac.compare_digest(row.key_hash, key_hash):
            return None
        user = (await session.execute(select(User).where(User.id == row.user_id))).scalar_one_or_none()
        if not user or not user.is_active:
            return None
        row.last_used_at = datetime.now(timezone.utc)
        await session.commit()
        session.expunge(user)
        session.expunge(row)
        return row, user


async def _audit(key: McpApiKey, user: User, tool: str, args: dict, outcome: str) -> None:
    try:
        async with async_session() as session:
            session.add(AuditLog(
                action=f"mcp.{tool}",
                old_value=f"key={key.name}",
                new_value=json.dumps({"args": args, "sonuc": outcome}, ensure_ascii=False)[:1000],
                user_id=user.id,
                user_email=user.email,
            ))
            await session.commit()
    except Exception as e:  # noqa: BLE001 — audit yazilamazsa arac sonucunu bozma
        logger.warning("MCP audit yazilamadi: %s", e)


async def _call_tool(request: Request, key: McpApiKey, user: User, params: dict) -> dict:
    name = params.get("name")
    if name not in _TOOL_NAMES:
        raise ToolError(f"Bilinmeyen arac: {name}")
    tool = next(t for t in TOOLS if t["name"] == name)
    args = _validate_args(tool, params.get("arguments"))
    is_write = name in _WRITE_TOOLS
    if is_write:
        _check_write_rate(key.id)
    try:
        async with _Api(request.app, user) as api:
            data = await _IMPL[name](api, args)
    except ToolError as e:
        if is_write:
            await _audit(key, user, name, args, f"hata: {e}")
        raise
    if is_write:
        await _audit(key, user, name, args, "tamam")
        logger.info("MCP yazma: %s %s (key=%s)", name, args, key.name)
    text = json.dumps(data, ensure_ascii=False, default=str)
    return {"content": [{"type": "text", "text": text}], "isError": False}


AKTIF_ESIK = timedelta(hours=24)


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


@router.get("/durum")
async def mcp_durum(_admin: User = Depends(require_admin)):
    """Panel icin MCP baglanti durumu (yalniz admin). Anahtar hash'i/degeri DONMEZ."""
    now = datetime.now(timezone.utc)
    async with async_session() as session:
        rows = (await session.execute(
            select(McpApiKey, User.email).join(User, User.id == McpApiKey.user_id, isouter=True)
            .order_by(McpApiKey.created_at)
        )).all()
        writes = (await session.execute(
            select(AuditLog).where(AuditLog.action.like("mcp.%"))
            .order_by(AuditLog.created_at.desc()).limit(15)
        )).scalars().all()

    keys = []
    for k, email in rows:
        keys.append({
            "name": k.name,
            "user_email": email,
            "created_at": _iso(k.created_at),
            "last_used_at": _iso(k.last_used_at),
            "revoked": k.revoked_at is not None,
            "revoked_at": _iso(k.revoked_at),
        })
    active_keys = [k for k, _ in rows if k.revoked_at is None]
    last_used = max((k.last_used_at for k in active_keys if k.last_used_at), default=None)
    if not active_keys:
        state = "anahtar_yok"
    elif last_used and now - last_used <= AKTIF_ESIK:
        state = "aktif"
    elif last_used:
        state = "bosta"
    else:
        state = "kullanilmadi"

    recent = []
    for w in writes:
        try:
            nv = json.loads(w.new_value or "{}")
        except ValueError:
            nv = {}
        args = dict(nv.get("args") or {})
        recent.append({
            "at": _iso(w.created_at),
            "tool": w.action.removeprefix("mcp."),
            "key": (w.old_value or "").removeprefix("key="),
            "istek_sahibi": args.pop("istek_sahibi", None),
            "args": args,
            "sonuc": nv.get("sonuc"),
        })

    tools = []
    for t in TOOLS:
        s = _stats_tools.get(t["name"]) or {"calls": 0, "errors": 0, "last_at": None, "last_error": None}
        tools.append({
            "name": t["name"],
            "write": t["name"] in _WRITE_TOOLS,
            "calls": s["calls"],
            "errors": s["errors"],
            "last_at": _iso(s["last_at"]),
            "last_error": s["last_error"],
        })

    return ApiResponse(success=True, data={
        "state": state,
        "endpoint": "/api/mcp",
        "server": {"name": SERVER_NAME, "version": SERVER_VERSION, "protocols": list(SUPPORTED_PROTOCOLS)},
        "limits": {"write_limit": WRITE_LIMIT, "write_window_s": WRITE_WINDOW_S,
                   "min_target": MCP_MIN_TARGET, "max_target": MCP_MAX_TARGET},
        "last_used_at": _iso(last_used),
        "stats_since": _iso(_STATS_STARTED),
        "last_call": {"at": _iso(_stats_last_call["at"]), "tool": _stats_last_call["tool"],
                      "key": _stats_last_call["key"]},
        "auth_fails": _stats_auth["fails"],
        "last_auth_fail_at": _iso(_stats_auth["last_fail_at"]),
        "keys": keys,
        "tools": tools,
        "recent_writes": recent,
    })


@router.get("")
async def mcp_get():
    # Stateless sunucu: sunucu->istemci SSE akisi yok.
    return Response(status_code=405, headers={"Allow": "POST"})


@router.delete("")
async def mcp_delete():
    return Response(status_code=405, headers={"Allow": "POST"})


@router.post("")
async def mcp_post(request: Request):
    auth = await _authenticate(request)
    if auth is None:
        _stats_auth["fails"] += 1
        _stats_auth["last_fail_at"] = datetime.now(timezone.utc)
        return JSONResponse(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": "Yetkisiz"}},
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
    key, user = auth

    try:
        msg = await request.json()
    except Exception:  # noqa: BLE001
        return JSONResponse(_rpc_error(None, -32700, "Parse error"), status_code=400)
    if isinstance(msg, list) or not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return JSONResponse(_rpc_error(None, -32600, "Invalid Request"), status_code=400)

    method = msg.get("method")
    id_ = msg.get("id")
    if id_ is None:
        # Bildirim (notifications/initialized vb.) veya istemci yaniti: kabul et, govde yok.
        return Response(status_code=202)

    params = msg.get("params") or {}
    if method == "initialize":
        requested = params.get("protocolVersion")
        version = requested if requested in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
        return JSONResponse(_rpc_result(id_, {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": (
                "Ev termostati. Once termostat_durum ile durumu oku. Yazma araclarinda "
                "istek_sahibi zorunlu. Hedef derece ev geneli tektir."
            ),
        }))
    if method == "ping":
        return JSONResponse(_rpc_result(id_, {}))
    if method == "tools/list":
        return JSONResponse(_rpc_result(id_, {"tools": TOOLS}))
    if method == "tools/call":
        tool_name = params.get("name")
        tool_name = tool_name if tool_name in _TOOL_NAMES else "(bilinmeyen)"
        try:
            result = await _call_tool(request, key, user, params)
            _note_call(tool_name, key.name, None)
        except ToolError as e:
            result = {"content": [{"type": "text", "text": str(e)}], "isError": True}
            _note_call(tool_name, key.name, str(e))
        except Exception:  # noqa: BLE001
            logger.exception("MCP arac hatasi: %s", params.get("name"))
            result = {"content": [{"type": "text", "text": "Sunucu hatasi"}], "isError": True}
            _note_call(tool_name, key.name, "Sunucu hatasi")
        return JSONResponse(_rpc_result(id_, result))
    return JSONResponse(_rpc_error(id_, -32601, f"Method not found: {method}"))


# ---------------------------------------------------------------------------
# CLI: anahtar yonetimi
# ---------------------------------------------------------------------------


async def _cli_create(name: str) -> None:
    from app.models.database import init_db
    from app.routers.auth import hash_password

    await init_db()
    email = f"{name}@mcp.local"
    async with async_session() as session:
        user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if user is None:
            user = User(
                email=email,
                # Giris yapilamaz: parola kimseye verilmez, hemen unutulur.
                password_hash=hash_password(secrets.token_urlsafe(48)),
                display_name=f"MCP: {name}",
                role="user",
                is_active=True,
            )
            session.add(user)
            await session.flush()
        old = (await session.execute(select(McpApiKey).where(McpApiKey.name == name))).scalar_one_or_none()
        key = "tmcp_" + secrets.token_urlsafe(32)
        if old is not None:
            old.key_hash = _hash_key(key)
            old.revoked_at = None
            old.user_id = user.id
        else:
            session.add(McpApiKey(name=name, key_hash=_hash_key(key), user_id=user.id))
        await session.commit()
    print(key)


async def _cli_revoke(name: str) -> None:
    async with async_session() as session:
        row = (await session.execute(select(McpApiKey).where(McpApiKey.name == name))).scalar_one_or_none()
        if row is None:
            print("yok")
            return
        row.revoked_at = datetime.now(timezone.utc)
        await session.commit()
    print("iptal edildi")


if __name__ == "__main__":
    import asyncio
    import sys

    if len(sys.argv) == 3 and sys.argv[1] == "anahtar-olustur":
        asyncio.run(_cli_create(sys.argv[2]))
    elif len(sys.argv) == 3 and sys.argv[1] == "anahtar-iptal":
        asyncio.run(_cli_revoke(sys.argv[2]))
    else:
        print("kullanim: python -m app.mcp_server anahtar-olustur|anahtar-iptal <ad>")
        sys.exit(2)
