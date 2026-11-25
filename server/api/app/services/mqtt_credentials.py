"""MQTT credential management for device provisioning.

Manages Mosquitto password file and ACL entries for dynamically
provisioned ESP32 devices. The passwd file is on a shared Docker
volume between the API and Mosquitto containers.

SAFETY: All file writes are atomic (write-tmp + fsync + rename).
A partial write or a crash mid-write cannot corrupt the live file
or produce NULL bytes — the file always contains either the old
content or the new content, never something in between.
"""

import base64
import hashlib
import logging
import os
import secrets
import string
import subprocess
import tempfile
from pathlib import Path

logger = logging.getLogger("tonbil.mqtt_credentials")

# Shared volume path — mounted in both api and mosquitto containers
MQTT_PASSWD_FILE = os.getenv("MQTT_PASSWD_FILE", "/mosquitto/config/passwd")
MQTT_ACL_FILE = os.getenv("MQTT_ACL_FILE", "/mosquitto/config/acl")

# Password generation config
PASSWORD_LENGTH = 32
PASSWORD_ALPHABET = string.ascii_letters + string.digits + "!@#$%^&*"

# Mosquitto PBKDF2-SHA512 hash parameters
MOSQUITTO_HASH_PREFIX = "$7$"
MOSQUITTO_HASH_ITERATIONS = 101
MOSQUITTO_SALT_LENGTH = 12
MOSQUITTO_KEY_LENGTH = 64


# passwd/acl dosyalarini API (uid tonbil) yazar, mosquitto (uid 1883) OKUR.
# 0600 ile yazilinca mosquitto bir sonraki reload/restart'ta "Unable to open pwfile"
# verip TUM istemcileri reddediyordu (2026-11-25 canlida yasandi). Icerik PBKDF2
# hash'leri; volume yalniz bu iki container'da. Daha dar izin icin ortak GID gerekir (S15).
BROKER_FILE_MODE = 0o644


# ---------------------------------------------------------------------------
# Atomic file I/O helpers
# ---------------------------------------------------------------------------
def _atomic_write_text(path: Path, content: str, mode: int = BROKER_FILE_MODE) -> None:
    """Atomically write text to a file.

    Guarantees that the target file contains either the OLD content or the
    NEW content — never a partial write, never NULL bytes from an extent
    allocated-but-not-written. Used for passwd and ACL files which are
    consumed by mosquitto and must always be parseable.

    Implementation:
        1. Create a temp file in the same directory (so rename is atomic on
           the same filesystem).
        2. Write content + flush + os.fsync (force kernel to disk).
        3. Chmod to desired mode.
        4. os.replace() — POSIX atomic rename.
        5. fsync parent directory to ensure rename hits disk.

    Raises:
        OSError: if the temp file or rename fails.
    """
    parent = path.parent
    parent.mkdir(parents=True, exist_ok=True)

    # NamedTemporaryFile-style but we manage cleanup ourselves
    fd, tmp_path = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, str(path))  # atomic on POSIX
        # fsync the directory so the rename is durable
        try:
            dir_fd = os.open(str(parent), os.O_DIRECTORY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except (OSError, AttributeError):
            # Best effort — not all filesystems support directory fsync
            pass
    except Exception:
        # Cleanup tmp on any failure
        try:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _atomic_append_text(path: Path, content: str, mode: int = BROKER_FILE_MODE) -> None:
    """Atomically append text to a file (read-modify-write).

    A naive `open(path, "a")` is NOT atomic — a partial write can leave the
    file with an unterminated last line. This helper reads the current
    content, concatenates, then atomically writes the result.
    """
    existing = ""
    if path.exists():
        existing = path.read_text(encoding="utf-8")
    _atomic_write_text(path, existing + content, mode=mode)


def _snapshot_text(path: Path) -> str | None:
    """Take an in-memory snapshot of a file's content (for rollback)."""
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8")


def _restore_snapshot(path: Path, snapshot: str | None, mode: int = BROKER_FILE_MODE) -> None:
    """Restore a file from a snapshot taken with _snapshot_text()."""
    if snapshot is None:
        # File didn't exist before — remove if we created one
        try:
            if path.exists():
                path.unlink()
        except OSError as e:
            logger.warning("Could not remove file during rollback: %s", e)
        return
    try:
        _atomic_write_text(path, snapshot, mode=mode)
    except Exception as e:
        logger.error("Rollback failed for %s: %s", path, e)


# ---------------------------------------------------------------------------
# Credential generation
# ---------------------------------------------------------------------------
def generate_password() -> str:
    """Generate a cryptographically secure random password.

    32 chars, alphanumeric + special characters.
    Uses secrets module for CSPRNG.
    """
    return "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(PASSWORD_LENGTH))


def generate_mqtt_username(device_id: str) -> str:
    """Generate MQTT username from device_id.

    Format: dev_{device_id}
    """
    return f"dev_{device_id}"


def generate_credentials(device_id: str) -> dict:
    """Generate complete MQTT credentials for a device.

    Args:
        device_id: Device identifier (e.g., "sensor-A1B2")

    Returns:
        Dict with username, password, and topic info
    """
    username = generate_mqtt_username(device_id)
    password = generate_password()

    topics = {
        "telemetry": f"tonbil/devices/{device_id}/telemetry",
        "status": f"tonbil/devices/{device_id}/status",
        "command": f"tonbil/devices/{device_id}/command",
        "config": f"tonbil/devices/{device_id}/config",
    }

    return {
        "username": username,
        "password": password,
        "topics": topics,
    }


# ---------------------------------------------------------------------------
# Mosquitto PBKDF2-SHA512 hashing (pure Python)
# ---------------------------------------------------------------------------
def _mosquitto_hash_password(password: str) -> str:
    """Generate a Mosquitto-compatible PBKDF2-SHA512 password hash.

    Mosquitto password file format (v7):
        $7$<iterations>$<base64_salt>$<base64_hash>
    """
    salt = secrets.token_bytes(MOSQUITTO_SALT_LENGTH)
    dk = hashlib.pbkdf2_hmac(
        "sha512",
        password.encode("utf-8"),
        salt,
        MOSQUITTO_HASH_ITERATIONS,
        dklen=MOSQUITTO_KEY_LENGTH,
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    hash_b64 = base64.b64encode(dk).decode("ascii")
    return f"{MOSQUITTO_HASH_PREFIX}{MOSQUITTO_HASH_ITERATIONS}${salt_b64}${hash_b64}"


# ---------------------------------------------------------------------------
# Public API: add / remove credentials
# ---------------------------------------------------------------------------
def add_to_mosquitto(username: str, password: str) -> bool:
    """Add or update a user in the Mosquitto passwd file.

    Generates a Mosquitto-compatible PBKDF2-SHA512 hash in pure Python
    and writes it ATOMICALLY to the shared passwd file.

    Returns:
        True if successful, False otherwise
    """
    passwd_path = Path(MQTT_PASSWD_FILE)
    try:
        _write_passwd_entry(passwd_path, username, password)
        _signal_mosquitto_reload()
        return True
    except Exception as e:
        logger.error("Failed to write passwd file: %s", e)
        return False


def remove_from_mosquitto(username: str) -> bool:
    """Remove a user from the Mosquitto passwd file (atomic)."""
    passwd_path = Path(MQTT_PASSWD_FILE)
    try:
        if not passwd_path.exists():
            logger.warning("Passwd file not found: %s", passwd_path)
            return False

        lines = passwd_path.read_text(encoding="utf-8").splitlines()
        filtered = [
            line
            for line in lines
            if not line.startswith(f"{username}:")
        ]

        if len(filtered) == len(lines):
            logger.warning("User not found in passwd file: %s", username)
            return False

        _atomic_write_text(passwd_path, "\n".join(filtered) + "\n", mode=BROKER_FILE_MODE)
        logger.info("MQTT credential removed from passwd file: %s", username)

        _remove_acl_entry(username)
        _signal_mosquitto_reload()
        return True
    except Exception as e:
        logger.error("Failed to remove from passwd file: %s", e)
        return False


def add_acl_entry(username: str, device_id: str) -> bool:
    """Add device-specific ACL entry to Mosquitto ACL file (atomic)."""
    acl_path = Path(MQTT_ACL_FILE)

    acl_block = f"""
# --- Device: {device_id} (auto-provisioned) ---
user {username}
topic write tonbil/devices/{device_id}/telemetry
topic write tonbil/devices/{device_id}/status
topic read tonbil/devices/{device_id}/command
topic read tonbil/devices/{device_id}/config
topic read tonbil/system/time
"""

    try:
        # Check if entry already exists
        if acl_path.exists():
            existing = acl_path.read_text(encoding="utf-8")
            if f"user {username}" in existing:
                logger.info("ACL entry already exists for: %s", username)
                return True

        _atomic_append_text(acl_path, acl_block, mode=BROKER_FILE_MODE)
        logger.info("ACL entry added for: %s (%s)", username, device_id)
        return True
    except Exception as e:
        logger.error("Failed to add ACL entry: %s", e)
        return False


# ---------------------------------------------------------------------------
# Transactional helpers (for callers that want rollback on failure)
# ---------------------------------------------------------------------------
def snapshot_passwd_and_acl() -> dict:
    """Take a snapshot of passwd and ACL for rollback purposes.

    Returns a dict that can be passed to restore_passwd_and_acl() if a
    subsequent operation fails partway through.
    """
    return {
        "passwd": _snapshot_text(Path(MQTT_PASSWD_FILE)),
        "acl": _snapshot_text(Path(MQTT_ACL_FILE)),
    }


def restore_passwd_and_acl(snapshot: dict) -> None:
    """Restore passwd and ACL from a snapshot taken before a failed op."""
    _restore_snapshot(Path(MQTT_PASSWD_FILE), snapshot.get("passwd"), mode=BROKER_FILE_MODE)
    _restore_snapshot(Path(MQTT_ACL_FILE), snapshot.get("acl"), mode=BROKER_FILE_MODE)
    _signal_mosquitto_reload()
    logger.warning("MQTT passwd/ACL rolled back from snapshot")


# ---------------------------------------------------------------------------
# Internal: passwd entry writer (atomic, hashed)
# ---------------------------------------------------------------------------
def _write_passwd_entry(passwd_path: Path, username: str, password: str) -> None:
    """Write or update a hashed entry in the passwd file (ATOMIC).

    Generates a Mosquitto-compatible PBKDF2-SHA512 hash for the password.
    Removes existing entry for the username if present, then appends new one.
    """
    lines: list[str] = []
    if passwd_path.exists():
        lines = [
            line
            for line in passwd_path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith(f"{username}:")
        ]

    hashed = _mosquitto_hash_password(password)
    lines.append(f"{username}:{hashed}")

    _atomic_write_text(passwd_path, "\n".join(lines) + "\n", mode=BROKER_FILE_MODE)
    logger.info("Wrote hashed passwd entry for: %s", username)


def _strip_acl_block(lines: list[str], username: str) -> list[str]:
    """`user <username>` satirini, ardindaki `topic` satirlarini ve hemen ustundeki
    `# --- Device: ...` basligini cikar. Diger kullanicilarin bloklarina DOKUNMAZ.

    (Onceki surum herhangi bir '(auto-provisioned)' basligini gorunce o blogun basligini
    siliyor, hedef kullanicinin blogunu ise birakiyordu: iptal edilen cihazin ACL'i kaliyordu.)
    """
    out: list[str] = []
    skipping = False
    for line in lines:
        st = line.strip()
        if st == f"user {username}":
            skipping = True
            if out and out[-1].strip().startswith("# --- Device:"):
                out.pop()
            continue
        if skipping:
            if st.startswith("topic "):
                continue
            skipping = False
        out.append(line)
    return out


def _remove_acl_entry(username: str) -> None:
    """Remove ACL block for a specific user from the ACL file (atomic)."""
    acl_path = Path(MQTT_ACL_FILE)
    if not acl_path.exists():
        return

    try:
        lines = acl_path.read_text(encoding="utf-8").splitlines()
        filtered = _strip_acl_block(lines, username)
        if filtered == lines:
            return
        _atomic_write_text(acl_path, "\n".join(filtered) + "\n", mode=BROKER_FILE_MODE)
        logger.info("ACL entry removed for: %s", username)
    except Exception as e:
        logger.error("Failed to remove ACL entry: %s", e)


def _signal_mosquitto_reload() -> None:
    """Signal Mosquitto to reload its configuration via SIGHUP."""
    try:
        result = subprocess.run(
            ["pkill", "-HUP", "mosquitto"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            logger.info("Sent SIGHUP to mosquitto for config reload")
            return
    except FileNotFoundError:
        pass
    except Exception:
        pass

    logger.warning(
        "Could not signal mosquitto to reload. "
        "Changes will take effect on next mosquitto restart."
    )
