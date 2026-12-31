try:
    import tkinter as tk
    from tkinter import messagebox, Menu, ttk
except ImportError:
    tk = None
    messagebox = None
    Menu = None
    ttk = None
import subprocess, os, sys, ctypes
import hashlib
import hmac
import requests
from requests.adapters import HTTPAdapter
import json
import webbrowser
import platform
import urllib.parse
try:
    import win32event
    import win32api
    import winerror
except ImportError:
    win32event = None
    win32api = None
    winerror = None
try:
    import win32job
except ImportError:
    win32job = None
try:
    import winreg
except ImportError:
    winreg = None
import atexit
import locale
import threading
import time
import tempfile
import shutil
import base64
import socket
import concurrent.futures
import random
import re
import socks                
import urllib3.contrib.socks

CURRENT_VERSION = "3.1.12"
SUB_DOMAIN = "sub.xiexievpn.com"
API_ENDPOINTS = [
    "https://payapi.xiexievpn.com",
    "https://vvv.xiexievpn.com"
]
ALLOWED_UPDATE_HOSTS = frozenset({
    "xiexievpn.com",
    "www.xiexievpn.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
})
ALLOWED_GITHUB_OWNER = "xiexievpn"
SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")
WIN_SYSTEM_PROXY_ADDR = "127.0.0.1:1080"
WIN_PROXY_OVERRIDE = (
    "localhost;127.*;10.*;172.16.*;172.17.*;172.18.*;172.19.*;172.20.*;"
    "172.21.*;172.22.*;172.23.*;172.24.*;172.25.*;172.26.*;172.27.*;"
    "172.28.*;172.29.*;172.30.*;172.31.*;192.168.*;<local>;*.xiexievpn.com;xiexievpn.com"
)
WIN_AUTOSTART_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
WIN_AUTOSTART_VALUE_NAME = "XiexieVPN"
SINGLE_INSTANCE_MUTEX_NAME = "XieXieVPN_SingleInstance_Mutex"

proxy_state = 0
is_manual_switching = False
pending_autostart = False
current_region = None
current_uuid = None
current_protocol = None
window = None
config_ready = False
protocol_label = None
penalized_protocol = None
penalty_until = 0
current_node_url = None
last_proxy_outbound = None
login_repair_done = False
is_updating = False
_expired_notice_shown = False
singbox_process = None
_singbox_job_handle = None
_singbox_lock = threading.Lock()
_cleanup_lock = threading.Lock()
_shutdown_cleanup_done = False
active_use_tun = True
active_tun_stack = "mixed"
active_strict_route = True
mutex = None
lang_data = {}

try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

def get_system_language():
    try:
        lang_code, _ = locale.getdefaultlocale()
        if lang_code and lang_code.startswith(('zh_CN', 'zh_TW', 'zh_HK', 'zh_SG')):
            return 'zh'
        return 'en'
    except:
        return 'en'

def load_language():
    global lang_data
    try:
        with open(resource_path("languages.json"), "r", encoding="utf-8") as f:
            languages = json.load(f)
        system_lang = get_system_language()
        lang_data = languages.get(system_lang, languages['en'])
    except Exception:
        lang_data = {
            "app_title": "xiexie vpn",
            "login_title": "login",
            "login_prompt": "your access code:",
            "open_vpn": "open vpn",
            "close_vpn": "close vpn",
            "autostart": "autostart",
            "switch_region": "switch region",
            "auto_login": "automatically login next time",
            "login_button": "login",
            "copy": "copy",
            "paste": "paste",
            "select_all": "select all",
            "region_url": "https://xiexievpn.com/cn/app.html",
            "messages": {}
        }

    if "protocol_label" not in lang_data:
        lang_data["protocol_label"] = "Protocol"
    if "protocol_auto" not in lang_data:
        lang_data["protocol_auto"] = "Auto"
    msgs = lang_data.get("messages", {})
    default_msgs = {
        "expired": "This code has expired",
        "speed_testing": "Speed testing...",
        "speed_test_failed": "Speed test failed",
        "degrading": "Network blocked, smart fallback...",
        "repairing_network": "Resetting system network...",
        "repair_failed": "Network self-repair failed. Startup will continue.",
        "update_blocked_url": "Untrusted update download URL. Please download manually from https://xiexievpn.com.",
        "update_verified_launch": "Update downloaded. Restart Xiexie VPN now?",
    }
    for k, v in default_msgs.items():
        if k not in msgs:
            msgs[k] = v
    lang_data["messages"] = msgs

def get_text(key):
    return lang_data.get(key, key)

def get_message(key):
    return lang_data.get("messages", {}).get(key, key)

def get_exe_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))

def resource_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        candidate = os.path.join(sys._MEIPASS, relative_path)
        if os.path.exists(candidate):
            return candidate
        exe_candidate = os.path.join(get_exe_dir(), relative_path)
        if os.path.exists(exe_candidate):
            return exe_candidate
        return candidate
    base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)

def get_persistent_path(filename):
    if platform.system() == "Windows":
        appdata = os.getenv('APPDATA') or os.path.expanduser("~")
        folder = os.path.join(appdata, "XieXieVPN")
    else:
        home = os.path.expanduser("~")
        folder = os.path.join(home, ".XieXieVPN")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, filename)

def get_config_path():
    # Write runtime config.json into user-writable AppData instead of the executable directory
    # so running from read-only folders works cleanly without permission errors.
    return get_persistent_path("config.json")

def is_admin():
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False

def init_runtime_mode():
    """Use Global TUN mode by default when elevated; fall back to System Proxy if UAC was declined."""
    global active_use_tun
    if sys.platform == "win32":
        active_use_tun = bool(is_admin())
    else:
        active_use_tun = True

def ensure_single_instance():
    global mutex
    load_language()

    if win32event is not None and win32api is not None and winerror is not None:
        try:
            mutex = win32event.CreateMutex(None, False, SINGLE_INSTANCE_MUTEX_NAME)
            last_error = win32api.GetLastError()
            if last_error == winerror.ERROR_ALREADY_EXISTS:
                if messagebox is not None:
                    messagebox.showwarning(get_text("login_title"), get_message("already_running"))
                sys.exit(0)
        except Exception:
            pass

    # Elevate via clean native ShellExecuteW("runas") for seamless Global TUN mode.
    if sys.platform == "win32" and not is_admin():
        if request_tun_elevation():
            sys.exit(0)

    init_runtime_mode()

def compare_versions(version1, version2):
    try:
        v1_parts = [int(x) for x in version1.split('.')]
        v2_parts = [int(x) for x in version2.split('.')]
        max_len = max(len(v1_parts), len(v2_parts))
        v1_parts.extend([0] * (max_len - len(v1_parts)))
        v2_parts.extend([0] * (max_len - len(v2_parts)))
        for i in range(max_len):
            if v1_parts[i] < v2_parts[i]: return -1
            elif v1_parts[i] > v2_parts[i]: return 1
        return 0
    except Exception:
        return 0

def is_allowed_update_url(url):
    """Strictly validate update URLs against the trusted HTTPS domain/prefix allowlist."""
    if not isinstance(url, str) or not url:
        return False
    if url != url.strip():
        return False
    if "\\" in url or any(ord(ch) <= 32 or ord(ch) == 127 for ch in url):
        return False
    try:
        parsed = urllib.parse.urlsplit(url)
    except Exception:
        return False

    if parsed.scheme.lower() != "https":
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    try:
        port = parsed.port
    except ValueError:
        return False
    if port not in (None, 443):
        return False

    host = (parsed.hostname or "").lower()
    if not host or host.endswith("."):
        return False

    raw_path = parsed.path or ""
    if not raw_path.startswith("/") or len(raw_path) <= 1:
        return False
    unquoted_path = urllib.parse.unquote(raw_path)
    if "\\" in unquoted_path or any(ord(ch) <= 31 or ord(ch) == 127 for ch in unquoted_path):
        return False

    raw_segments = [seg for seg in raw_path.split("/") if seg]
    decoded_segments = [seg for seg in unquoted_path.split("/") if seg]
    if any(seg in (".", "..") for seg in raw_segments) or any(seg in (".", "..") for seg in decoded_segments):
        return False

    if host in ALLOWED_UPDATE_HOSTS:
        return True
    if host == "github.com":
        return (
            len(raw_segments) >= 2
            and len(decoded_segments) >= 2
            and raw_segments[0].lower() == ALLOWED_GITHUB_OWNER
            and decoded_segments[0].lower() == ALLOWED_GITHUB_OWNER
        )
    return False

def resolve_allowed_redirect(current_url, location):
    """Resolve an HTTP redirect Location header and verify it stays within the allowlist."""
    if not isinstance(location, str) or not location.strip():
        return None
    next_url = urllib.parse.urljoin(current_url, location.strip())
    if not is_allowed_update_url(next_url):
        return None
    return next_url

def is_valid_sha256_hex(value):
    return isinstance(value, str) and bool(SHA256_HEX_RE.fullmatch(value.strip()))

def compute_file_sha256(local_path):
    digest = hashlib.sha256()
    with open(local_path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest().lower()

def verify_file_sha256(local_path, expected_sha256):
    """Verify SHA-256 digest of a downloaded file; fails closed on missing/malformed/mismatched hash."""
    if not is_valid_sha256_hex(expected_sha256):
        return False, "missing_or_invalid_sha256", ""
    if not local_path or not os.path.isfile(local_path):
        return False, "file_missing", ""
    try:
        actual = compute_file_sha256(local_path)
    except Exception:
        return False, "read_error", ""
    expected = expected_sha256.strip().lower()
    if hmac.compare_digest(actual, expected):
        return True, "ok", actual
    return False, "sha256_mismatch", actual

def _validate_update_binary(local_path, expected_size=None):
    try:
        if not os.path.exists(local_path):
            return False
        actual_size = os.path.getsize(local_path)
        if expected_size and actual_size != expected_size:
            return False
        if actual_size < 64 * 1024:
            return False
        with open(local_path, 'rb') as f:
            return f.read(2) == b'MZ'
    except Exception:
        return False

def _resolve_download_url(session, start_url, no_proxy, max_redirects=5):
    """Follow HTTP redirects manually, enforcing the HTTPS allowlist at every hop."""
    if not is_allowed_update_url(start_url):
        return None
    current_url = start_url
    for _ in range(max_redirects):
        with session.get(
            current_url,
            headers={"Range": "bytes=0-0", "Accept-Encoding": "identity"},
            stream=True,
            timeout=(8, 15),
            proxies=no_proxy,
            allow_redirects=False
        ) as resp:
            if resp.status_code in (301, 302, 303, 307, 308):
                next_url = resolve_allowed_redirect(current_url, resp.headers.get("Location"))
                if not next_url:
                    return None
                current_url = next_url
                continue
            return current_url
    return None

def download_file(url, local_path, progress_callback=None, expected_sha256=None):
    if not is_allowed_update_url(url):
        return False
    if expected_sha256 is not None and not is_valid_sha256_hex(expected_sha256):
        return False

    no_proxy = {"http": None, "https": None}
    chunk_span = 2 * 1024 * 1024
    read_block = 65536
    max_workers = 6

    session = requests.Session()
    session.trust_env = False
    adapter = HTTPAdapter(pool_connections=8, pool_maxsize=8)
    session.mount("https://", adapter)

    def _cleanup_partial():
        try:
            if os.path.exists(local_path):
                os.remove(local_path)
        except Exception:
            pass

    def _post_verify(expected_size=None):
        if not _validate_update_binary(local_path, expected_size=expected_size):
            _cleanup_partial()
            return False
        if expected_sha256 is not None:
            ok_hash, _, _ = verify_file_sha256(local_path, expected_sha256)
            if not ok_hash:
                _cleanup_partial()
                return False
        return True

    try:
        resolved_url = _resolve_download_url(session, url, no_proxy)
        if not resolved_url or not is_allowed_update_url(resolved_url):
            return False

        total_size = 0
        supports_range = False
        try:
            with session.get(
                resolved_url,
                headers={"Range": "bytes=0-0", "Accept-Encoding": "identity"},
                stream=True,
                timeout=(8, 15),
                proxies=no_proxy,
                allow_redirects=False
            ) as probe:
                if probe.status_code == 206:
                    cr = probe.headers.get("Content-Range", "")
                    if "/" in cr:
                        total_part = cr.split("/")[-1].strip()
                        if total_part.isdigit():
                            total_size = int(total_part)
                            supports_range = total_size > chunk_span
        except Exception:
            pass

        if supports_range and total_size > 0:
            try:
                if progress_callback:
                    progress_callback(0, total_size)
                ranges = [
                    (start, min(start + chunk_span - 1, total_size - 1))
                    for start in range(0, total_size, chunk_span)
                ]
                lock = threading.Lock()
                cancel_event = threading.Event()
                downloaded = [0]

                with open(local_path, 'wb') as out_f:
                    out_f.truncate(total_size)

                    def fetch_slice(byte_range):
                        start, end = byte_range
                        expected_len = end - start + 1
                        for attempt in range(3):
                            if cancel_event.is_set():
                                raise RuntimeError("Download cancelled")
                            attempt_bytes = 0
                            buf = bytearray()
                            try:
                                with session.get(
                                    resolved_url,
                                    headers={
                                        "Range": f"bytes={start}-{end}",
                                        "Accept-Encoding": "identity"
                                    },
                                    stream=True,
                                    timeout=(8, 25),
                                    proxies=no_proxy,
                                    allow_redirects=False
                                ) as resp:
                                    if resp.status_code != 206:
                                        raise RuntimeError(f"HTTP {resp.status_code}")
                                    for piece in resp.iter_content(chunk_size=read_block):
                                        if cancel_event.is_set():
                                            raise RuntimeError("Download cancelled")
                                        if not piece:
                                            continue
                                        buf.extend(piece)
                                        n = len(piece)
                                        attempt_bytes += n
                                        with lock:
                                            downloaded[0] += n
                                            cur_dl = downloaded[0]
                                        if progress_callback:
                                            progress_callback(cur_dl, total_size)
                                if len(buf) != expected_len:
                                    raise RuntimeError("Incomplete slice")
                                with lock:
                                    out_f.seek(start)
                                    out_f.write(buf)
                                return True
                            except Exception:
                                if attempt_bytes:
                                    with lock:
                                        downloaded[0] = max(0, downloaded[0] - attempt_bytes)
                                        cur_dl = downloaded[0]
                                    if progress_callback:
                                        progress_callback(cur_dl, total_size)
                                if attempt == 2:
                                    cancel_event.set()
                                    raise
                                time.sleep(0.8 * (attempt + 1))

                    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
                        futures = [executor.submit(fetch_slice, r) for r in ranges]
                        for fut in futures:
                            fut.result()

                if _post_verify(expected_size=total_size):
                    return True
            except Exception:
                _cleanup_partial()

        for attempt in range(2):
            try:
                if progress_callback:
                    progress_callback(0, 0)
                with session.get(
                    resolved_url,
                    headers={"Accept-Encoding": "identity"},
                    stream=True,
                    timeout=(10, 30),
                    proxies=no_proxy,
                    allow_redirects=False
                ) as response:
                    response.raise_for_status()
                    expected_len = int(response.headers.get("Content-Length") or 0)
                    cur_dl = 0
                    with open(local_path, 'wb') as f:
                        for chunk in response.iter_content(chunk_size=read_block):
                            if not chunk:
                                continue
                            f.write(chunk)
                            cur_dl += len(chunk)
                            if progress_callback:
                                progress_callback(cur_dl, expected_len)
                if _post_verify(expected_size=expected_len if expected_len > 0 else None):
                    return True
            except Exception:
                _cleanup_partial()
                if attempt == 0:
                    time.sleep(1)
        return False
    finally:
        session.close()

def _release_single_instance_mutex():
    global mutex
    if mutex is not None and win32api is not None:
        try:
            win32api.CloseHandle(mutex)
        except Exception:
            pass
    mutex = None

def _exit_for_mandatory_update():
    try:
        cleanup_proxy_silent(final=True)
    except Exception:
        pass
    try:
        if window is not None:
            window.destroy()
    except Exception:
        pass
    _release_single_instance_mutex()
    sys.exit(0)

def get_update_manifest_url():
    if get_system_language() == "zh":
        return "https://xiexievpn.com/cn/win/version.json"
    return "https://xiexievpn.com/en/win/version.json"

def check_for_updates():
    manifest_url = get_update_manifest_url()
    if not is_allowed_update_url(manifest_url):
        return None
    session = requests.Session()
    session.trust_env = False
    try:
        no_proxy = {"http": None, "https": None}
        response = session.get(manifest_url, timeout=5, proxies=no_proxy, allow_redirects=False)
        if response.status_code == 200:
            update_info = response.json()
            latest_version = update_info.get("version", "0.0.0")
            min_version = update_info.get("minVersion", "0.0.0")
            if compare_versions(CURRENT_VERSION, latest_version) < 0:
                if compare_versions(CURRENT_VERSION, min_version) < 0:
                    update_info["updateType"] = "force"
                return update_info
    except Exception:
        pass
    finally:
        session.close()
    return None

def _get_detached_spawn_flags():
    if sys.platform != "win32":
        return 0
    detached = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
    new_group = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
    return detached | new_group

def cleanup_stale_old_exe(current_exe=None, retries=3, retry_delay=0.15):
    """Silently remove leftover <exe>.old created during atomic self-update."""
    if current_exe is None:
        if not getattr(sys, "frozen", False):
            return False
        current_exe = os.path.abspath(sys.executable)
    old_path = f"{current_exe}.old"
    if not os.path.exists(old_path):
        return False
    attempts = max(1, int(retries))
    for attempt in range(attempts):
        try:
            os.remove(old_path)
            return True
        except FileNotFoundError:
            return False
        except OSError:
            if attempt < attempts - 1 and retry_delay > 0:
                time.sleep(retry_delay)
    return False

def _can_write_in_dir(directory):
    if not directory or not os.path.isdir(directory):
        return False
    probe = os.path.join(directory, f".xiexievpn_write_probe_{os.getpid()}.tmp")
    try:
        with open(probe, "wb") as f:
            f.write(b"")
        os.remove(probe)
        return True
    except OSError:
        try:
            if os.path.exists(probe):
                os.remove(probe)
        except OSError:
            pass
        return False

def _select_update_download_path(expected_hash=None):
    if getattr(sys, "frozen", False):
        current_exe = os.path.abspath(sys.executable)
        exe_parent = os.path.dirname(current_exe)
        if _can_write_in_dir(exe_parent):
            return f"{current_exe}.new"
    suffix = expected_hash[:8] if expected_hash else str(os.getpid())
    return os.path.join(tempfile.gettempdir(), f"xiexievpn_update_{suffix}.exe")

def apply_verified_exe_update(verified_new_path, current_exe=None, is_frozen=None):
    """Pure-Python atomic in-place .exe replacement (no .bat, VBS, PowerShell, or installer args).

    Windows permits renaming a running executable:
      1. Stage verified binary beside current_exe as <current_exe>.new
      2. Remove stale <current_exe>.old if present
      3. Rename running <current_exe> -> <current_exe>.old
      4. Move verified <current_exe>.new -> <current_exe> (rolling back on error)
      5. Launch the replaced <current_exe> detached

    Falls back cleanly to launching the verified downloaded .exe directly if the install
    directory is read-only (PermissionError) or when running unfrozen in dev mode.
    """
    if is_frozen is None:
        is_frozen = bool(getattr(sys, "frozen", False))
    target_exe = os.path.abspath(current_exe or sys.executable)
    src_new = os.path.abspath(verified_new_path)
    spawn_flags = _get_detached_spawn_flags()

    if not is_frozen or not os.path.isfile(target_exe):
        subprocess.Popen(
            [src_new],
            cwd=os.path.dirname(src_new) or None,
            creationflags=spawn_flags,
            close_fds=True,
        )
        return "fallback_launched", src_new

    staged_new = f"{target_exe}.new"
    backup_old = f"{target_exe}.old"
    renamed_current = False
    created_staged_copy = False
    fallback_path = src_new

    try:
        if os.path.normcase(src_new) != os.path.normcase(staged_new):
            try:
                os.replace(src_new, staged_new)
            except OSError:
                shutil.copy2(src_new, staged_new)
                created_staged_copy = True
        fallback_path = staged_new if os.path.exists(staged_new) else src_new

        if os.path.exists(backup_old):
            os.remove(backup_old)

        os.replace(target_exe, backup_old)
        renamed_current = True

        try:
            os.replace(staged_new, target_exe)
        except OSError:
            # Roll back so the user is never left without an executable.
            try:
                os.replace(backup_old, target_exe)
                renamed_current = False
            except OSError:
                pass
            raise

        if created_staged_copy:
            try:
                if os.path.exists(src_new):
                    os.remove(src_new)
            except OSError:
                pass

        subprocess.Popen(
            [target_exe],
            cwd=os.path.dirname(target_exe) or None,
            creationflags=spawn_flags,
            close_fds=True,
        )
        return "replaced", target_exe
    except OSError:
        if renamed_current and os.path.exists(backup_old) and not os.path.exists(target_exe):
            try:
                os.replace(backup_old, target_exe)
            except OSError:
                pass
        if created_staged_copy and os.path.exists(staged_new) and os.path.exists(src_new):
            try:
                os.remove(staged_new)
            except OSError:
                pass
            fallback_path = src_new

        launch_target = fallback_path if os.path.exists(fallback_path) else src_new
        if launch_target.lower().endswith(".new") and os.path.exists(launch_target):
            temp_exe = os.path.join(tempfile.gettempdir(), f"xiexievpn_updated_{os.getpid()}.exe")
            try:
                os.replace(launch_target, temp_exe)
                launch_target = temp_exe
            except OSError:
                try:
                    shutil.copy2(launch_target, temp_exe)
                    launch_target = temp_exe
                except OSError:
                    pass

        subprocess.Popen(
            [launch_target],
            cwd=os.path.dirname(launch_target) or None,
            creationflags=spawn_flags,
            close_fds=True,
        )
        return "fallback_launched", launch_target

def download_and_replace(download_url, expected_sha256=None, is_force=False):
    """Download, verify (including SHA-256 when provided), and atomically replace direct-run .exe."""
    global is_updating
    if not is_allowed_update_url(download_url):
        if messagebox is not None:
            messagebox.showerror(get_text("app_title"), get_message("update_blocked_url"))
        if is_force:
            _exit_for_mandatory_update()
        return

    raw_hash = expected_sha256.strip().lower() if isinstance(expected_sha256, str) and expected_sha256.strip() else None
    if raw_hash is not None and not is_valid_sha256_hex(raw_hash):
        if messagebox is not None:
            messagebox.showerror(get_text("app_title"), get_message("download_failed"))
        if is_force:
            _exit_for_mandatory_update()
        return

    is_updating = True
    target_url = download_url.strip()
    expected_hash = raw_hash
    temp_path = _select_update_download_path(expected_hash)

    try:
        download_window = tk.Toplevel(window) if window else tk.Toplevel()
        download_window.title(get_text("app_title"))
        download_window.geometry("360x130")
        try:
            download_window.iconbitmap(resource_path("favicon.ico"))
        except Exception:
            pass
        download_window.resizable(False, False)
        download_window.protocol("WM_DELETE_WINDOW", lambda: None)
        if window:
            download_window.transient(window)
            download_window.grab_set()

        tk.Label(download_window, text=get_message("updating"), font=("Arial", 10, "bold")).pack(pady=(15, 5))
        progress = ttk.Progressbar(download_window, mode='determinate', maximum=100)
        progress.pack(pady=5, padx=20, fill='x')
        detail_label = tk.Label(download_window, text="0%", font=("Arial", 8), fg="gray")
        detail_label.pack(pady=(2, 10))

        state = {
            "downloaded": 0,
            "total": 0,
            "done": False,
            "ok": False,
            "start_time": time.time()
        }

        def on_progress(dl_bytes, total_bytes):
            state["downloaded"] = dl_bytes
            state["total"] = total_bytes

        def worker():
            try:
                state["ok"] = download_file(
                    target_url,
                    temp_path,
                    progress_callback=on_progress,
                    expected_sha256=expected_hash
                )
            except Exception:
                state["ok"] = False
            finally:
                state["done"] = True

        def finish_update():
            global is_updating
            try:
                if window:
                    download_window.grab_release()
                download_window.destroy()
            except Exception:
                pass

            if not state["ok"]:
                is_updating = False
                try:
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
                except Exception:
                    pass
                messagebox.showerror(get_text("app_title"), get_message("download_failed"))
                if is_force:
                    _exit_for_mandatory_update()
                return

            # Silently verify SHA-256 right before applying when provided by version.json.
            if expected_hash is not None:
                verified_ok, _, _ = verify_file_sha256(temp_path, expected_hash)
                if not verified_ok:
                    is_updating = False
                    try:
                        if os.path.exists(temp_path):
                            os.remove(temp_path)
                    except Exception:
                        pass
                    messagebox.showerror(get_text("app_title"), get_message("download_failed"))
                    if is_force:
                        _exit_for_mandatory_update()
                    return

            if not is_force and not messagebox.askyesno(get_text("app_title"), get_message("update_verified_launch")):
                is_updating = False
                return

            try:
                cleanup_proxy_silent(final=True)
            except Exception:
                pass
            _release_single_instance_mutex()

            # Atomically replace running xiexievpn.exe in-place and relaunch (no .bat or installer args).
            apply_verified_exe_update(temp_path)
            sys.exit(0)

        def poll_progress():
            dl = state["downloaded"]
            total = state["total"]
            elapsed = max(0.1, time.time() - state["start_time"])
            speed = dl / elapsed
            speed_str = f"{speed / 1048576:.2f} MB/s" if speed >= 1048576 else f"{speed / 1024:.0f} KB/s"

            if total > 0:
                pct = min(100.0, dl * 100.0 / total)
                progress["value"] = pct
                detail_label.config(
                    text=f"{pct:.0f}%  ({dl / 1048576:.1f} / {total / 1048576:.1f} MB · {speed_str})"
                )
            elif dl > 0:
                detail_label.config(text=f"{dl / 1048576:.1f} MB · {speed_str}")

            if state["done"]:
                finish_update()
            else:
                download_window.after(150, poll_progress)

        threading.Thread(target=worker, daemon=True).start()
        download_window.after(150, poll_progress)
    except Exception as e:
        is_updating = False
        messagebox.showerror("Error", f"Update failed: {e}")
        if is_force:
            _exit_for_mandatory_update()

def show_update_dialog(update_info):
    global is_updating
    if is_updating or not isinstance(update_info, dict):
        return
    update_type = update_info.get("updateType", "optional")
    is_force = (update_type == "force")
    version = update_info.get("version", "")
    notes = update_info.get("releaseNotes", "")
    download_url = (update_info.get("downloadUrl") or "").strip()
    # Silently verify SHA-256 when provided in version.json, without failing if absent.
    expected_sha256 = (update_info.get("sha256") or "").strip() or None

    if not is_allowed_update_url(download_url):
        messagebox.showerror(get_text("app_title"), get_message("update_blocked_url"))
        if is_force:
            _exit_for_mandatory_update()
        return

    title = get_message("update_required") if is_force else get_message("update_available")
    prompt_header = get_message("force_update_msg") if is_force else get_message("optional_update_msg")
    body = f"{prompt_header}\n\n{version}\n\n{notes}" if notes else f"{prompt_header}\n\n{version}"
    if messagebox.askyesno(title, body):
        download_and_replace(download_url, expected_sha256=expected_sha256, is_force=is_force)
    elif is_force:
        _exit_for_mandatory_update()

AUTOSTART_FILE = get_persistent_path("autostart_state.txt")

def save_autostart_state(state: bool):
    with open(AUTOSTART_FILE, "w", encoding="utf-8") as f:
        f.write("1" if state else "0")

def load_autostart_state() -> bool:
    if os.path.exists(AUTOSTART_FILE):
        with open(AUTOSTART_FILE, "r", encoding="utf-8") as f:
            return f.read().strip() == "1"
    return False

exe_dir = get_exe_dir()

def save_uuid(uuid):
    with open(get_persistent_path("uuid.txt"), "w", encoding="utf-8") as f:
        f.write(uuid)

def load_uuid():
    path_ = get_persistent_path("uuid.txt")
    if os.path.exists(path_):
        with open(path_, "r", encoding="utf-8") as f:
            return f.read().strip()
    return None

def remove_uuid_file():
    path_ = get_persistent_path("uuid.txt")
    if os.path.exists(path_):
        os.remove(path_)

def test_tcp_ping(host, port):
    try:
        st = time.time()
        with socket.create_connection((host, int(port)), timeout=3):
            return (time.time() - st) * 1000
    except Exception:
        return float('inf')

def create_direct_session():
    session = requests.Session()
    session.trust_env = False
    return session

def post_api_with_failover(path, payload, timeouts=(7, 10), stop_statuses=(), treat_read_timeout_as_sent=False):
    last_err = None
    last_resp = None
    with create_direct_session() as session:
        for idx, base_url in enumerate(API_ENDPOINTS):
            timeout_val = timeouts[idx] if idx < len(timeouts) else timeouts[-1]
            try:
                resp = session.post(
                    f"{base_url}{path}",
                    json=payload,
                    headers={"Content-Type": "application/json"},
                    proxies={"http": None, "https": None},
                    timeout=timeout_val
                )
                if (200 <= resp.status_code < 300) or (400 <= resp.status_code < 500) or (resp.status_code in stop_statuses):
                    return resp
                last_resp = resp
            except requests.exceptions.ReadTimeout as e:
                if treat_read_timeout_as_sent:
                    return None
                last_err = e
            except Exception as e:
                last_err = e
    if last_resp is not None:
        return last_resp
    raise last_err if last_err else RuntimeError("Network error")

def _build_tun_inbound(stack=None, strict_route=None):
    return {
        "type": "tun",
        "tag": "tun-in",
        "interface_name": "xiexievpn",
        "address": ["172.19.0.1/30"],
        "mtu": 1360,
        "auto_route": True,
        "strict_route": active_strict_route if strict_route is None else bool(strict_route),
        "stack": active_tun_stack if stack is None else stack,
        "sniff": True,
        "sniff_override_destination": True
    }

def _atomic_write_json(target_path, data):
    target_dir = os.path.dirname(os.path.abspath(target_path))
    os.makedirs(target_dir, exist_ok=True)
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(prefix=".cfg_", suffix=".tmp", dir=target_dir)
        with os.fdopen(fd, "w", encoding="utf-8") as wf:
            json.dump(data, wf, indent=4)
            wf.flush()
            try:
                os.fsync(wf.fileno())
            except OSError:
                pass
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
        raise

def generate_singbox_config(proxy_outbound, use_tun=None, config_path=None):
    global last_proxy_outbound
    last_proxy_outbound = proxy_outbound
    effective_tun = active_use_tun if use_tun is None else bool(use_tun)

    control_plane_domains = [
        "payapi.xiexievpn.com",
        "vvv.xiexievpn.com",
        "sub.xiexievpn.com",
        "xiexievpn.com"
    ]
    inbounds = []
    if effective_tun:
        inbounds.append(_build_tun_inbound())
    inbounds.extend([
        {
            "type": "mixed",
            "tag": "mixed-in",
            "listen": "127.0.0.1",
            "listen_port": 10808,
            "sniff": True,
            "sniff_override_destination": True
        },
        {
            "type": "mixed",
            "tag": "mixed-in2",
            "listen": "127.0.0.1",
            "listen_port": 1080,
            "sniff": True,
            "sniff_override_destination": True
        }
    ])
    config_data = {
        "log": {"level": "error"},
        "dns": {
            "servers": [
                {"tag": "dns-remote", "address": "https://1.1.1.1/dns-query", "address_resolver": "dns-local", "detour": "proxy"},
                {"tag": "dns-local", "address": "223.5.5.5", "detour": "direct"}
            ],
            "rules": [
                {"outbound": "any", "server": "dns-local"},
                {"domain_suffix": control_plane_domains, "server": "dns-local"},
                {"rule_set": ["geosite-cn"], "server": "dns-local"}
            ],
            "final": "dns-remote",
            "strategy": "ipv4_only"
        },
        "inbounds": inbounds,
        "outbounds": [
            proxy_outbound,
            {"type": "direct", "tag": "direct"},
            {"type": "block", "tag": "block"},
            {"type": "dns", "tag": "dns-out"}
        ],
        "route": {
            "rule_set": [
                {"tag": "geoip-cn", "type": "local", "format": "binary", "path": os.path.abspath(resource_path("geoip-cn.srs")).replace("\\", "/")},
                {"tag": "geosite-cn", "type": "local", "format": "binary", "path": os.path.abspath(resource_path("geosite-cn.srs")).replace("\\", "/")}
            ],
            "rules": [
                {"protocol": "dns", "outbound": "dns-out"},
                {"port": 53, "outbound": "dns-out"},
                {"domain_suffix": control_plane_domains, "outbound": "direct"},
                {"protocol": "bittorrent", "outbound": "direct"},
                {"ip_is_private": True, "outbound": "direct"},
                {"rule_set": ["geoip-cn", "geosite-cn"], "outbound": "direct"}
            ],
            "auto_detect_interface": True,
            "final": "proxy"
        }
    }
    target_path = config_path or get_config_path()
    _atomic_write_json(target_path, config_data)
    return True

def test_hy2_url_test(node):
    temp_port = random.randint(30000, 39999)
    config = {
        "log": {"level": "fatal"},
        "inbounds": [{"type": "mixed", "tag": "mixed-in", "listen": "127.0.0.1", "listen_port": temp_port}],
        "outbounds": [{
            "type": "hysteria2", "tag": "proxy", "server": node["host"], "server_port": node["port"],
            "password": node.get("uuid", ""), "tls": {"enabled": True, "server_name": node.get("sni", node["host"]), "insecure": False}
        }]
    }
    config_path = os.path.join(tempfile.gettempdir(), f"hy2_test_{temp_port}.json")
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f)

    proc = None
    session = None
    try:
        proc = subprocess.Popen(
            [resource_path("sing-box.exe"), "run", "-c", config_path],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=_get_create_no_window_flag()
        )
        ready = False
        deadline = time.time() + 3.0
        while time.time() < deadline:
            if proc.poll() is not None:
                return float('inf')
            try:
                with socket.create_connection(("127.0.0.1", temp_port), timeout=0.2):
                    ready = True
                    break
            except Exception:
                time.sleep(0.05)
        if not ready:
            return float('inf')
        time.sleep(0.1)

        proxies = {'http': f'socks5h://127.0.0.1:{temp_port}',
                   'https': f'socks5h://127.0.0.1:{temp_port}'}
        session = requests.Session()
        session.trust_env = False
        headers = {"Connection": "close"}

        cold_ms = None
        for attempt in range(2):
            try:
                st = time.time()
                resp = session.get("http://cp.cloudflare.com/generate_204",
                                   proxies=proxies, headers=headers, timeout=5)
                if resp.status_code != 204:
                    return float('inf')
                cold_ms = (time.time() - st) * 1000
                break
            except requests.exceptions.ConnectionError as ce:
                if attempt == 0:
                    time.sleep(0.15)
                    continue
                raise ce

        warm_times = []
        for _ in range(2):
            try:
                t0 = time.time()
                r2 = session.get("http://cp.cloudflare.com/generate_204",
                                 proxies=proxies, headers=headers, timeout=4)
                if r2.status_code == 204:
                    warm_times.append((time.time() - t0) * 1000)
            except Exception:
                pass

        return min(warm_times) if warm_times else cold_ms
    except Exception:
        return float('inf')
    finally:
        if session:
            try:
                session.close()
            except Exception:
                pass
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except Exception:
                pass
        try:
            os.remove(config_path)
        except Exception:
            pass

def extract_subscription_links(links_text):
    normalized_text = links_text or ""

    if "://" not in normalized_text:
        try:
            pad = len(normalized_text) % 4
            if pad:
                normalized_text += "=" * (4 - pad)
            normalized_text = base64.b64decode(normalized_text).decode("utf-8")
        except Exception:
            pass

    links = []
    for line in normalized_text.strip().splitlines():
        line = line.strip()
        if line.startswith("vless://") or line.startswith("hysteria2://") or line.startswith("hy2://"):
            links.append(line)
    return links

def get_single_vless_link(links_text):
    links = extract_subscription_links(links_text)
    if len(links) == 1 and links[0].startswith("vless://"):
        return links[0]
    return None

def extract_region_from_link(link):
    try:
        if "#" not in link:
            return None
        frag = urllib.parse.unquote(link.split("#", 1)[1]).strip().lower()
        if not frag:
            return None

        if frag.endswith("-hy2"):
            frag = frag[:-4]

        if frag in FLAG_TO_REGION:
            return frag

        if frag in REGION_TO_FLAG:
            return REGION_TO_FLAG[frag]

        for aws_region, flag_code in REGION_TO_FLAG.items():
            if frag.startswith(aws_region):
                return flag_code

        return None
    except Exception:
        return None

def speed_test_nodes(links_text):
    nodes = []

    for line in extract_subscription_links(links_text):
        try:
            protocol = "vless" if line.startswith("vless") else "hy2"
            main_part = line.split("://")[1]
            host_port = main_part.split("@")[1].split("?")[0].split("/")[0]
            host_parts = host_port.split(":")
            host = host_parts[0]
            port = int(host_parts[1]) if len(host_parts) > 1 else 443
            node_info = {"protocol": protocol, "url": line, "host": host, "port": port}
            if protocol == "hy2":
                node_info["uuid"] = main_part.split("@")[0]
                query_part = main_part.split("?")[1].split("#")[0] if "?" in main_part else ""
                node_info["sni"] = urllib.parse.parse_qs(query_part).get('sni', [host])[0]
            nodes.append(node_info)
        except:
            pass
            
    if not nodes:
        return None

    def test_node(node):
        if node["protocol"] == "hy2":
            node["ping"] = test_hy2_url_test(node)
        else:
            tcp_ping = test_tcp_ping(node["host"], node["port"])
            node["ping"] = tcp_ping * 3 + 100 if tcp_ping != float('inf') else float('inf')
        if penalized_protocol == node["protocol"] and time.time() < penalty_until:
            if node["ping"] != float('inf'):
                node["ping"] += 5000
        return node
        
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(10, max(1, len(nodes)))) as executor:
        results = list(executor.map(test_node, nodes))
        
    valid = [r for r in results if r["ping"] != float('inf')]
    if not valid:
        nodes[0]["ping"] = float('inf')
        return nodes[0]
        
    valid.sort(key=lambda x: x["ping"])
    best = valid[0]
    
    for n in valid:
        if n["protocol"] == "hy2" and n["ping"] - best["ping"] <= 50:
            best = n
            break
    return best

def write_vless_config(url_string):
    try:
        if not url_string.startswith("vless://"):
            return False
        uuid = url_string.split("@")[0].split("://")[1]
        main_part = url_string.split("@")[1]
        domain_port_part = main_part.split("?")[0]
        host = domain_port_part.split(":")[0]
        port = int(domain_port_part.split(":")[1]) if ":" in domain_port_part else 443

        domain = host.split(".")[0]
        query_part = url_string.split("?")[1].split("#")[0] if "?" in main_part else ""
        params = urllib.parse.parse_qs(query_part)

        sni = params.get('sni', [f"{domain}.rocketchats.xyz"])[0].replace("www.", "")
        public_key = params.get('pbk', [''])[0] or "mUzqKeHBc-s1m03iD8Dh1JoL2B9JwG5mMbimEoJ523o"
        short_id = params.get('sid', [''])[0]

        proxy_outbound = {
            "type": "vless", "tag": "proxy", "server": host, "server_port": port, "uuid": uuid, "flow": "xtls-rprx-vision",
            "tls": {
                "enabled": True, "server_name": sni,
                "utls": {"enabled": True, "fingerprint": "chrome"},
                "reality": {"enabled": True, "public_key": public_key, "short_id": short_id}
            },
            "packet_encoding": "xudp"
        }
        return generate_singbox_config(proxy_outbound)
    except Exception:
        return False

def write_hy2_config(url_string):
    try:
        main_part = url_string.split("://")[1]
        uuid = main_part.split("@")[0]
        host_port = main_part.split("@")[1].split("?")[0].split("/")[0]
        host = host_port.split(":")[0]
        port = int(host_port.split(":")[1]) if ":" in host_port else 443
        query_part = main_part.split("?")[1].split("#")[0] if "?" in main_part else ""
        sni = urllib.parse.parse_qs(query_part).get('sni', [host])[0]

        proxy_outbound = {
            "type": "hysteria2", "tag": "proxy", "server": host, "server_port": port, "password": uuid,
            "tls": {"enabled": True, "server_name": sni, "insecure": False}
        }
        return generate_singbox_config(proxy_outbound)
    except Exception:
        return False

def parse_and_write_config_async(links_text, callback=None, skip_speed_test=False, force_restart=False):
    global current_protocol, config_ready, pending_autostart
    
    if not skip_speed_test and 'protocol_label' in globals() and protocol_label and window:
        window.after(0, lambda: protocol_label.config(text=get_message("speed_testing"), fg="orange"))
        
    def task():
        global current_protocol, config_ready, pending_autostart, current_node_url, current_region
        if skip_speed_test:
            single_vless_link = get_single_vless_link(links_text)
            if single_vless_link:
                best_node = {"protocol": "vless", "url": single_vless_link, "ping": float('inf')}
            else:
                best_node = None
        else:
            best_node = speed_test_nodes(links_text)
        if not best_node:
            if 'protocol_label' in globals() and protocol_label and window:
                window.after(0, lambda: protocol_label.config(text=get_message("speed_test_failed"), fg="red"))
            if callback and window:
                window.after(0, lambda: callback(False))
            return

        if not force_restart and best_node["url"] == current_node_url and config_ready:
            if callback and window:
                window.after(0, lambda: callback(True))
            return
        if force_restart and best_node["url"] == current_node_url and config_ready and proxy_state == 1 and is_singbox_core_healthy() and check_proxy_connectivity():
            if 'protocol_label' in globals() and protocol_label and window:
                def _restore_label():
                    p_text = "VLESS ⚡" if current_protocol == "vless" else "HY2 🚀"
                    protocol_label.config(text=f"{get_text('protocol_label')}: {p_text}", fg="green")
                window.after(0, _restore_label)
            if callback and window:
                window.after(0, lambda: callback(True))
            return
            
        if best_node["protocol"] == "vless":
            success = write_vless_config(best_node["url"])
        else:
            success = write_hy2_config(best_node["url"])
            
        if success:
            current_protocol = best_node["protocol"]
            config_ready = True
            current_node_url = best_node["url"]
            selected_region = extract_region_from_link(best_node["url"])
            if selected_region:
                current_region = selected_region
            
            def update_ui():
                global pending_autostart, proxy_state
                if 'protocol_label' in globals() and protocol_label:
                    p_text = "VLESS ⚡" if current_protocol == "vless" else "HY2 🚀"
                    ping_text = f"{int(best_node['ping'])}ms" if best_node['ping'] != float('inf') else "Blind"
                    if penalized_protocol and time.time() < penalty_until and current_protocol != penalized_protocol:
                        p_text += " (↓ fallback)"
                    protocol_label.config(text=f"{get_text('protocol_label')}: {p_text} ({ping_text})", fg="green")
                update_region_display()
                
                if pending_autostart:
                    pending_autostart = False
                    set_general_proxy(show_success_msg=False)
                elif proxy_state == 1:
                    try:
                        start_singbox_core()
                    except Exception:
                        proxy_state = 0
                        if 'btn_close_proxy' in globals() and btn_close_proxy:
                            btn_close_proxy.config(state="disabled")
                        if 'btn_general_proxy' in globals() and btn_general_proxy:
                            btn_general_proxy.config(state="normal")
                elif 'btn_general_proxy' in globals() and btn_general_proxy and proxy_state == 0:
                    btn_general_proxy.config(state="normal")
                
                if callback:
                    callback(True)
                    
            if window:
                window.after(0, update_ui)
        else:
            if callback and window:
                window.after(0, lambda: callback(False))
                
    threading.Thread(target=task, daemon=True).start()

def _handle_session_expired_on_ui():
    global proxy_state, pending_autostart, _expired_notice_shown
    pending_autostart = False
    try:
        stop_singbox_core(kill_stray=True)
    except Exception:
        try:
            disable_win_system_proxy()
        except Exception:
            pass
    proxy_state = 0
    try:
        if 'btn_close_proxy' in globals() and btn_close_proxy:
            btn_close_proxy.config(state="disabled")
        if 'btn_general_proxy' in globals() and btn_general_proxy:
            btn_general_proxy.config(state="normal")
        if 'protocol_label' in globals() and protocol_label:
            protocol_label.config(text=get_message("expired"), fg="red")
    except Exception:
        pass
    if not _expired_notice_shown:
        _expired_notice_shown = True
        if messagebox is not None:
            try:
                messagebox.showwarning(get_text("app_title"), get_message("expired"))
            except Exception:
                pass

def _notify_session_expired():
    if window is not None:
        try:
            window.after(0, _handle_session_expired_on_ui)
            return
        except Exception:
            pass
    _handle_session_expired_on_ui()

def fetch_subscription(uuid, from_watchdog=False):
    global current_region
    
    def task():
        global current_region, current_protocol, penalized_protocol, penalty_until, _expired_notice_shown
        links_text = ""
        prev_region = current_region
        region_changed = False
        sub_expired = False
        userinfo_expired = False
        userinfo_ok = False
        
        try:
            with create_direct_session() as session:
                resp = session.get(
                    f"https://{SUB_DOMAIN}/sub/{uuid}?t={int(time.time())}",
                    timeout=5,
                    proxies={"http": None, "https": None}
                )
            if resp.status_code == 200:
                links_text = resp.text.strip()
            elif resp.status_code == 403:
                sub_expired = True
        except Exception:
            pass
        
        try:
            response = post_api_with_failover("/getuserinfo", {"code": uuid}, timeouts=(7, 10))
            if response.status_code == 200:
                userinfo_ok = True
                _expired_notice_shown = False
                data = response.json()
                zone = data.get("zone", "")
                v2rayurl = data.get("v2rayurl", "")
                
                if zone:
                    mapped_region = REGION_TO_FLAG.get(zone, zone)
                    if prev_region and prev_region != mapped_region:
                        region_changed = True
                    current_region = mapped_region
                    if window:
                        window.after(0, update_region_display)
                
                if not links_text and v2rayurl:
                    links_text = v2rayurl
                
                if not v2rayurl and not zone:
                    try:
                        post_api_with_failover(
                            "/adduser",
                            {"code": uuid},
                            timeouts=((2, 2), (2, 2)),
                            treat_read_timeout_as_sent=True
                        )
                    except:
                        pass
                    if window:
                        window.after(3000, lambda: fetch_subscription(uuid, from_watchdog=from_watchdog))
                    return
                
                if not v2rayurl and zone:
                    if window:
                        window.after(3000, lambda: fetch_subscription(uuid, from_watchdog=from_watchdog))
                    return
            elif response.status_code == 403:
                userinfo_expired = True
        except:
            pass

        if userinfo_expired or (sub_expired and not userinfo_ok):
            _notify_session_expired()
            return
            
        if links_text:
            _expired_notice_shown = False
            if from_watchdog and get_single_vless_link(links_text):
                penalized_protocol = None
                penalty_until = 0
                parse_and_write_config_async(links_text, skip_speed_test=True, force_restart=True)
            else:
                if from_watchdog:
                    if region_changed:
                        penalized_protocol = None
                        penalty_until = 0
                    else:
                        penalized_protocol = current_protocol
                        penalty_until = time.time() + 300
                        if 'protocol_label' in globals() and protocol_label and window:
                            window.after(0, lambda: protocol_label.config(
                                text=get_message("degrading"), fg="red"))
                parse_and_write_config_async(links_text, force_restart=from_watchdog)
            
    threading.Thread(target=task, daemon=True).start()

REGION_TO_FLAG = {
    "us-west-2": "us",
    "ap-northeast-2": "jp",
    "ap-northeast-1": "jj",
    "ap-southeast-1": "si",
    "eu-central-1": "ge"
}
FLAG_TO_REGION = {v: k for k, v in REGION_TO_FLAG.items()}
REGIONS = [
    ("jp", "ap-northeast-2"), ("us", "us-west-2"), ("jj", "ap-northeast-1"),
    ("si", "ap-southeast-1"), ("ge", "eu-central-1")
]

_TkToplevelBase = tk.Toplevel if tk is not None else object

class RegionSelector(_TkToplevelBase):
    def __init__(self, parent, current_zone, uuid):
        super().__init__(parent)
        self.parent = parent
        self.current_zone = current_zone
        self.uuid = uuid
        self.selected_flag = None
        self.switching = False
        self.max_progress = 0
        self.target_flag_code = None
        
        self.title(get_message("select_region"))
        self.geometry("480x360")
        self.iconbitmap(resource_path("favicon.ico"))
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self.close_window)

        main_frame = tk.Frame(self)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

        self.title_label = tk.Label(main_frame, text=get_message("select_region"), font=("Arial", 14, "bold"))
        self.title_label.pack(pady=(0, 15))

        self.current_label = tk.Label(main_frame, font=("Arial", 10), fg="blue")
        self.current_label.pack(pady=(0, 10))
        
        txt = f"{get_message('current_region')}: {get_message(f'region_{current_zone}')}" if current_zone else f"{get_message('current_region')}: {get_message('region_loading')}"
        self.current_label.config(text=txt)

        self.create_flag_grid(main_frame)
    
    def force_ui_refresh(self):
        self.update_idletasks()
        self.update()
        if sys.platform == 'win32':
            self.after(1, lambda: self.update())

    def create_flag_grid(self, parent):
        flag_frame = tk.Frame(parent)
        flag_frame.pack(fill=tk.BOTH, expand=True)
        self.flag_buttons = {}
        for idx, (flag_code, aws_region) in enumerate(REGIONS):
            row = idx // 4
            col = idx % 4
            btn_frame = tk.Frame(flag_frame, relief=tk.SOLID, bd=1)
            btn_frame.grid(row=row, column=col, padx=8, pady=8, sticky="nsew")
            flag_frame.grid_rowconfigure(row, weight=1)
            flag_frame.grid_columnconfigure(col, weight=1)
            try:
                flag_path = resource_path(f"flags/{flag_code}.png")
                if PIL_AVAILABLE and os.path.exists(flag_path):
                    pil_image = Image.open(flag_path).resize((40, 30), Image.Resampling.LANCZOS)
                    flag_image = ImageTk.PhotoImage(pil_image)
                    flag_label = tk.Label(btn_frame, image=flag_image, cursor="hand2")
                    flag_label.image = flag_image
                    flag_label.pack(pady=2)
                else:
                    flag_label = tk.Label(btn_frame, text=flag_code.upper(), font=("Arial", 12, "bold"), cursor="hand2")
                    flag_label.pack(pady=2)
                
                name_label = tk.Label(btn_frame, text=get_message(f"region_{flag_code}"), font=("Arial", 8), cursor="hand2")
                name_label.pack()
                
                for w in [flag_label, name_label, btn_frame]:
                    w.bind("<Button-1>", lambda e, f=flag_code: self.on_flag_click(f))
                    
                self.flag_buttons[flag_code] = btn_frame
                if flag_code == self.current_zone:
                    self.highlight_flag(flag_code)
            except Exception:
                pass
    
    def highlight_flag(self, flag_code):
        for code, btn in self.flag_buttons.items():
            if code == flag_code:
                btn.config(relief=tk.RIDGE, bd=3, bg="#e8f5e9")
            else:
                btn.config(relief=tk.SOLID, bd=1, bg="SystemButtonFace")
    
    def on_flag_click(self, flag_code):
        if self.switching or flag_code == self.current_zone:
            return
        self.selected_flag = flag_code
        self.highlight_flag(flag_code)
        self.switch_region(flag_code)
    
    def switch_region(self, flag_code):
        global proxy_state, is_manual_switching
        is_manual_switching = True
        
        self.switching = True
        self.protocol("WM_DELETE_WINDOW", lambda: None)
        self.was_vpn_on = (proxy_state == 1)

        if self.was_vpn_on:
            try:
                stop_singbox_core()
            except Exception:
                pass
            proxy_state = 0
            try:
                if 'btn_close_proxy' in globals() and btn_close_proxy:
                    btn_close_proxy.config(state="disabled")
                if 'btn_general_proxy' in globals() and btn_general_proxy:
                    btn_general_proxy.config(state="normal")
            except Exception:
                pass

        self.max_progress = 0
        self.target_flag_code = flag_code
        self._update_progress_display(get_message("switching_region"))
        self.force_ui_refresh()
        
        for btn in self.flag_buttons.values():
            for child in btn.winfo_children():
                child.config(state="disabled")

        self.after(200, lambda: self._start_switch_thread(flag_code))
    
    def _start_switch_thread(self, flag_code):
        thread = threading.Thread(target=self._switch_region_thread, args=(flag_code,))
        thread.daemon = True
        thread.start()
    
    def _switch_region_thread(self, flag_code):
        max_retries = 2
        
        for attempt in range(max_retries):
            try:
                response = post_api_with_failover(
                    "/switch",
                    {"code": self.uuid, "newZone": flag_code},
                    timeouts=((8, 10), (10, 10)),
                    stop_statuses=(504,),
                    treat_read_timeout_as_sent=True
                )
                if response is None or response.status_code in [202, 504]:
                    self._poll_switch_status(flag_code)
                    return
                elif response.status_code == 200:
                    try:
                        v2rayurl = (response.json() or {}).get("v2rayurl", "").strip()
                    except Exception:
                        v2rayurl = ""
                    if v2rayurl:
                        self.after(0, lambda url=v2rayurl: self._handle_poll_success(url))
                    else:
                        self._wait_for_config_update()
                    return
                elif response.status_code == 403:
                    try:
                        err_data = response.json()
                    except Exception:
                        err_data = {}
                    if err_data.get("code") == "TRIAL_SWITCH_LIMIT":
                        avail = err_data.get("availableZones") or []
                        names = [get_message(f"region_{z}") for z in avail if z]
                        if get_system_language() == 'zh':
                            if names:
                                msg = f"单机严限 8 人以保障带宽，该区试用席位已满。\n当前可秒切：【{'、'.join(names)}】，或升级会员解锁全区。"
                            else:
                                msg = "单机严限 8 人以保障带宽，各区试用席位暂满。\n请稍后再试，或升级会员解锁全区。"
                        else:
                            if names:
                                msg = f"Max 8 users/node for bandwidth — trial slots full here.\nInstant switch: [{', '.join(names)}], or upgrade to unlock all."
                            else:
                                msg = "Max 8 users/node for bandwidth — trial slots full.\nPlease try later, or upgrade to unlock all."
                        self.after(0, self._on_switch_failed, msg, True)
                        return
                    self.after(0, self._on_switch_failed, f"HTTP {response.status_code}")
                    return
                else:
                    if attempt < max_retries - 1:
                        time.sleep(3)
                        continue
                    else:
                        self.after(0, self._on_switch_failed, f"HTTP {response.status_code}")
                        return
            except Exception as e:
                if attempt < max_retries - 1:
                    time.sleep(3)
                    continue
                else:
                    self.after(0, self._on_switch_failed, str(e))
                    return

    def _poll_switch_status(self, flag_code):
        self.max_progress = 0
        
        for attempt in range(120):
            if not self.switching:
                return False
            try:
                response = post_api_with_failover("/getuserinfo", {"code": self.uuid}, timeouts=(7, 10))
                if response.status_code == 200:
                    data = response.json()
                    current_zone = data.get("zone", "")
                    vmname = data.get("vmname", "")

                    if current_zone and current_zone in REGION_TO_FLAG:
                        self.after(0, lambda z=current_zone: self._update_main_window_region(REGION_TO_FLAG.get(z, z), z))

                    if current_zone == self.target_flag_code and data.get("v2rayurl"):
                        self.after(0, lambda url=data.get("v2rayurl"): self._handle_poll_success(url))
                        return True
                    
                    if not vmname and data.get("v2rayurl") and self.target_flag_code != 'us':
                        self.after(0, lambda url=data.get("v2rayurl"): self._handle_poll_success(url))
                        return True
                    
                    vm_matches = (vmname.startswith("tt") and vmname[2:3].isdigit()) if self.target_flag_code == "jp" else vmname.startswith(f"{self.target_flag_code}tt")
                    if vmname and vm_matches:
                        try:
                            p_resp = post_api_with_failover("/createvmloading", {"vmname": vmname}, timeouts=(5, 7))
                            if p_resp.status_code == 200:
                                prog = p_resp.json().get("progress", 0)
                                
                                if prog >= 100:
                                    self.max_progress = 100
                                    self.after(0, lambda: self._update_progress_display(get_message("switch_success")))
                                    time.sleep(3)
                                    continue
                                
                                if prog > self.max_progress:
                                    self.max_progress = prog
                                    self.after(0, lambda p=prog: self._update_progress_display(f"{get_message('processing')}{p}%"))
                        except Exception:
                            pass

                    if attempt % 10 == 0:
                        est_prog = min(10 + attempt, 90)
                        if est_prog > self.max_progress:
                            self.max_progress = est_prog
                            self.after(0, lambda p=est_prog: self._update_progress_display(f"{get_message('processing')}{p}%"))
            except Exception:
                pass

            time.sleep(5)
        
        self.after(0, lambda: self._on_switch_failed("Timeout"))
        return False
    
    def _handle_poll_success(self, v2rayurl):
        self._update_progress_display(get_message("speed_testing"))
        parse_and_write_config_async(v2rayurl, callback=self._on_config_ready)

    def _on_config_ready(self, success):
        if success:
            self.max_progress = 100
            self._update_progress_display(get_message("switch_success"))
            self.after(1000, lambda: self._on_switch_success(self.target_flag_code))
        else:
            self._on_switch_failed("Config generation failed")

    def _update_progress_display(self, text):
        try:
            color = "black" if text == get_message("switch_success") else "red"
            self.title_label.config(text=text, fg=color)
        except:
            pass
    
    def _wait_for_config_update(self):
        for _ in range(200):
            if not self.switching:
                return
            try:
                resp = post_api_with_failover("/getuserinfo", {"code": self.uuid}, timeouts=(7, 10))
                if resp.status_code == 200:
                    data = resp.json()
                    v2rayurl = data.get("v2rayurl", "")
                    zone = data.get("zone", "")
                    if zone:
                        self.after(0, lambda z=zone: self._update_main_window_region(REGION_TO_FLAG.get(z, z), z))
                    if v2rayurl:
                        self.after(0, lambda url=v2rayurl: self._handle_poll_success(url))
                        return
            except:
                pass
            time.sleep(3)
    
    def _update_main_window_region(self, flag_code, zone):
        global current_region
        current_region = flag_code
        try:
            if 'region_label' in globals() and region_label:
                region_label.config(text=f"{get_message('current_region')}: {get_message(f'region_{flag_code}')}")
        except:
            pass

    def _on_switch_success(self, flag_code):
        global current_region, proxy_state, btn_general_proxy, btn_close_proxy, is_manual_switching, current_protocol, penalized_protocol
        
        self.protocol("WM_DELETE_WINDOW", self.close_window)
        
        current_region = flag_code
        self.current_zone = flag_code
        self._update_progress_display(get_message("switch_success"))
        update_region_display()

        if hasattr(self, 'was_vpn_on') and self.was_vpn_on:
            try:
                start_singbox_core()
                proxy_state = 1
                if 'btn_general_proxy' in globals() and btn_general_proxy:
                    btn_general_proxy.config(state="disabled")
                if 'btn_close_proxy' in globals() and btn_close_proxy:
                    btn_close_proxy.config(state="normal")
            except Exception:
                proxy_state = 0
                if 'btn_general_proxy' in globals() and btn_general_proxy:
                    btn_general_proxy.config(state="normal")
                if 'btn_close_proxy' in globals() and btn_close_proxy:
                    btn_close_proxy.config(state="disabled")
        
        penalized_protocol = None
        is_manual_switching = False
        self.after(2000, self.close_window)
    
    def _on_switch_failed(self, error_msg, is_limit_tip=False):
        global is_manual_switching, proxy_state, btn_general_proxy, btn_close_proxy, current_node_url
        self.protocol("WM_DELETE_WINDOW", self.close_window)
        self.title_label.config(text=get_message("select_region"), fg="black")
        for btn in self.flag_buttons.values():
            for child in btn.winfo_children():
                child.config(state="normal")
        self.highlight_flag(self.current_zone)
        if getattr(self, 'was_vpn_on', False):
            try:
                if is_limit_tip:
                    start_singbox_core()
                    proxy_state = 1
                    if 'btn_general_proxy' in globals() and btn_general_proxy:
                        btn_general_proxy.config(state="disabled")
                    if 'btn_close_proxy' in globals() and btn_close_proxy:
                        btn_close_proxy.config(state="normal")
                else:
                    proxy_state = 1
                    current_node_url = None
                    if 'btn_general_proxy' in globals() and btn_general_proxy:
                        btn_general_proxy.config(state="disabled")
                    if 'btn_close_proxy' in globals() and btn_close_proxy:
                        btn_close_proxy.config(state="normal")
                    fetch_subscription(self.uuid)
            except Exception:
                proxy_state = 0
                if 'btn_general_proxy' in globals() and btn_general_proxy:
                    btn_general_proxy.config(state="normal")
                if 'btn_close_proxy' in globals() and btn_close_proxy:
                    btn_close_proxy.config(state="disabled")
        self.switching = False
        is_manual_switching = False
        if is_limit_tip:
            messagebox.showinfo(get_text("app_title"), error_msg)
        else:
            messagebox.showerror("Error", f"{get_message('switch_failed')}: {error_msg}")
    
    def close_window(self):
        global is_manual_switching
        is_manual_switching = False
        self.grab_release()
        self.destroy()

def open_region_selector(uuid):
    RegionSelector(window, current_region, uuid)

def update_region_display():
    global region_label, current_region
    try:
        if 'region_label' in globals() and region_label:
            txt = f"{get_message('current_region')}: {get_message(f'region_{current_region}')}" if current_region else f"{get_message('current_region')}: {get_message('region_loading')}"
            region_label.config(text=txt)
    except:
        pass

def toggle_autostart():
    try:
        enabled = bool(chk_autostart.get())
        save_autostart_state(enabled)
        if winreg is None:
            return
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            WIN_AUTOSTART_REG_PATH,
            0,
            winreg.KEY_READ | winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                if getattr(sys, "frozen", False):
                    cmd_value = f'"{os.path.abspath(sys.executable)}" 1'
                else:
                    cmd_value = f'"{os.path.abspath(sys.executable)}" "{os.path.abspath(__file__)}" 1'
                winreg.SetValueEx(key, WIN_AUTOSTART_VALUE_NAME, 0, winreg.REG_SZ, cmd_value)
            else:
                try:
                    winreg.DeleteValue(key, WIN_AUTOSTART_VALUE_NAME)
                except FileNotFoundError:
                    pass
    except Exception as e:
        if messagebox is not None:
            messagebox.showerror("Error", f"{get_message('failed_autostart')}: {e}")

def _reacquire_single_instance_mutex():
    global mutex
    if win32event is None:
        return
    try:
        mutex = win32event.CreateMutex(None, False, SINGLE_INSTANCE_MUTEX_NAME)
    except Exception:
        mutex = None

def request_tun_elevation():
    """Elevate via clean native ShellExecuteW('runas') for Global TUN mode."""
    if sys.platform != "win32":
        return False
    released_mutex = False
    try:
        extra_args = [a for a in sys.argv[1:] if a != "--tun-mode"]
        if getattr(sys, "frozen", False):
            params = subprocess.list2cmdline(extra_args) if extra_args else ""
        else:
            params = subprocess.list2cmdline([os.path.abspath(__file__), *extra_args])
        _release_single_instance_mutex()
        released_mutex = True
        rc = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, params, None, 1
        )
        if int(rc) > 32:
            try:
                cleanup_proxy_silent(final=False)
            except Exception:
                pass
            return True
    except Exception:
        pass
    if released_mutex:
        _reacquire_single_instance_mutex()
    return False

def _get_create_no_window_flag():
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _ensure_singbox_job_object():
    global _singbox_job_handle
    if _singbox_job_handle is not None:
        return _singbox_job_handle
    if win32job is None:
        return None
    try:
        h_job = win32job.CreateJobObject(None, "")
        info = win32job.QueryInformationJobObject(
            h_job, win32job.JobObjectExtendedLimitInformation
        )
        info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(
            h_job, win32job.JobObjectExtendedLimitInformation, info
        )
        _singbox_job_handle = h_job
        return _singbox_job_handle
    except Exception:
        return None


def assign_singbox_to_job(proc):
    if proc is None or win32job is None:
        return False
    h_job = _ensure_singbox_job_object()
    if h_job is None:
        return False
    try:
        handle = getattr(proc, "_handle", None)
        if handle is not None:
            win32job.AssignProcessToJobObject(h_job, int(handle))
            return True
    except Exception:
        pass
    return False


def _is_our_win_proxy_server(server):
    s = str(server or "").strip().lower()
    if not s:
        return False
    for part in s.split(";"):
        addr = part.split("=", 1)[-1].strip()
        for prefix in ("http://", "https://", "socks://", "socks5://", "socks4://"):
            if addr.startswith(prefix):
                addr = addr[len(prefix):]
        if addr in ("127.0.0.1:1080", "127.0.0.1:10808", "127.0.0.1:10809"):
            return True
    return False


def _notify_win_proxy_change():
    if sys.platform != "win32":
        return
    try:
        wininet = ctypes.windll.wininet
        # INTERNET_OPTION_SETTINGS_CHANGED (39), INTERNET_OPTION_REFRESH (37)
        wininet.InternetSetOptionW(0, 39, 0, 0)
        wininet.InternetSetOptionW(0, 37, 0, 0)
    except Exception:
        pass


def enable_win_system_proxy(proxy_addr=WIN_SYSTEM_PROXY_ADDR):
    """Enable per-user Windows system proxy via HKCU winreg (no admin privileges needed)."""
    if winreg is None:
        return False
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, proxy_addr)
        winreg.SetValueEx(key, "ProxyOverride", 0, winreg.REG_SZ, WIN_PROXY_OVERRIDE)
    _notify_win_proxy_change()
    return True


def disable_win_system_proxy():
    """Disable per-user Windows system proxy if currently pointing to Xiexie VPN."""
    if winreg is None:
        return
    try:
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
            try:
                enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
            except OSError:
                enabled = 0
            try:
                server, _ = winreg.QueryValueEx(key, "ProxyServer")
            except OSError:
                server = ""
            if enabled == 1 and _is_our_win_proxy_server(server):
                winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 0)
                _notify_win_proxy_change()
    except Exception:
        pass


_clear_legacy_win_proxy = disable_win_system_proxy


def _has_win_proxy_residue():
    if winreg is None:
        return False
    try:
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ) as key:
            enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
            if enabled != 1:
                return False
            try:
                server, _ = winreg.QueryValueEx(key, "ProxyServer")
            except OSError:
                server = ""
            return _is_our_win_proxy_server(server)
    except Exception:
        return False


def _has_win_singbox_process():
    if sys.platform != "win32":
        return False
    try:
        res = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq sing-box.exe", "/NH"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=5,
            creationflags=_get_create_no_window_flag()
        )
        return res.returncode == 0 and "sing-box.exe" in (res.stdout or "").lower()
    except Exception:
        return False


def _has_win_tun_adapter():
    if sys.platform != "win32":
        return False
    try:
        res = subprocess.run(
            ["netsh", "interface", "show", "interface"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=5,
            creationflags=_get_create_no_window_flag()
        )
        return res.returncode == 0 and "xiexievpn" in (res.stdout or "").lower()
    except Exception:
        return False


def has_win_network_residue():
    if singbox_process is not None and singbox_process.poll() is None:
        return True
    return _has_win_proxy_residue() or _has_win_singbox_process() or _has_win_tun_adapter()


def stop_singbox_core(kill_stray=True):
    global singbox_process
    with _singbox_lock:
        proc = singbox_process
        singbox_process = None
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=2.5)
                    except Exception:
                        proc.kill()
                        try:
                            proc.wait(timeout=1.5)
                        except Exception:
                            pass
            except Exception:
                pass
            finally:
                try:
                    if proc.stderr:
                        proc.stderr.close()
                except Exception:
                    pass

        if kill_stray and _has_win_singbox_process():
            try:
                subprocess.run(
                    ["taskkill", "/IM", "sing-box.exe", "/F"],
                    capture_output=True,
                    timeout=5,
                    creationflags=_get_create_no_window_flag()
                )
            except Exception:
                pass

        disable_win_system_proxy()


_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_TUN_SYSTEM_STACK_ERROR_MARKERS = (
    "fix windows firewall for system stack",
    "error adding rule",
    "failed to get currentprofiles",
    "failed to create fwpolicy",
    "failed to initialize com",
    "failed to get rules",
    "error while checking rules for duplicate",
    "error creating rule object",
    "error setting property",
    "failed to get enumeration property on rules",
)
_TUN_STRICT_ROUTE_WFP_ERROR_MARKERS = (
    "fwpmengineopen0",
    "fwpmsublayeradd0",
    "fwpmfilteradd0",
    "getcurrentprocessappid",
)


def _strip_ansi(text):
    return _ANSI_ESCAPE_RE.sub("", text or "")


def _is_tun_system_stack_error(err_detail):
    low = (err_detail or "").lower()
    if any(marker in low for marker in _TUN_SYSTEM_STACK_ERROR_MARKERS):
        return True
    if "inbound/tun" in low and ("listen tcp4 " in low or "listen tcp6 " in low):
        return True
    return False


def _is_tun_strict_route_wfp_error(err_detail):
    low = (err_detail or "").lower()
    return any(marker in low for marker in _TUN_STRICT_ROUTE_WFP_ERROR_MARKERS)


def _patch_tun_inbound_config(config_path, stack=None, strict_route=None):
    try:
        with open(config_path, "r", encoding="utf-8") as rf:
            cfg = json.load(rf)
    except Exception:
        return False

    changed = False
    for inbound in cfg.get("inbounds", []):
        if isinstance(inbound, dict):
            if inbound.get("type") == "tun":
                if inbound.get("address") != ["172.19.0.1/30"]:
                    inbound["address"] = ["172.19.0.1/30"]
                    changed = True
                if inbound.get("mtu") != 1360:
                    inbound["mtu"] = 1360
                    changed = True
                if inbound.get("sniff") is not True:
                    inbound["sniff"] = True
                    changed = True
                if inbound.get("sniff_override_destination") is not True:
                    inbound["sniff_override_destination"] = True
                    changed = True
                if stack is not None and inbound.get("stack") != stack:
                    inbound["stack"] = stack
                    changed = True
                if strict_route is not None and inbound.get("strict_route") != strict_route:
                    inbound["strict_route"] = strict_route
                    changed = True
            elif inbound.get("type") == "mixed" or "sniff_override_destination" in inbound:
                if inbound.get("sniff") is not True:
                    inbound["sniff"] = True
                    changed = True
                if inbound.get("sniff_override_destination") is not True:
                    inbound["sniff_override_destination"] = True
                    changed = True

    if not changed:
        return False

    try:
        with open(config_path, "w", encoding="utf-8") as wf:
            json.dump(cfg, wf, indent=4)
        return True
    except Exception:
        return False


def _ensure_config_matches_mode(config_path, use_tun):
    """Ensure a persisted config.json matches current TUN vs System Proxy fallback mode."""
    try:
        with open(config_path, "r", encoding="utf-8") as rf:
            cfg = json.load(rf)
    except Exception:
        return False
    inbounds = cfg.get("inbounds", [])
    if not isinstance(inbounds, list):
        return False
    effective_tun = bool(use_tun)
    has_tun = any(isinstance(i, dict) and i.get("type") == "tun" for i in inbounds)
    changed = False
    if not effective_tun and has_tun:
        cfg["inbounds"] = [i for i in inbounds if not (isinstance(i, dict) and i.get("type") == "tun")]
        changed = True
    elif effective_tun and not has_tun:
        cfg["inbounds"] = [_build_tun_inbound()] + inbounds
        changed = True
    for inbound in cfg.get("inbounds", []):
        if isinstance(inbound, dict):
            if inbound.get("type") == "tun":
                if inbound.get("address") != ["172.19.0.1/30"]:
                    inbound["address"] = ["172.19.0.1/30"]
                    changed = True
                if inbound.get("mtu") != 1360:
                    inbound["mtu"] = 1360
                    changed = True
            if inbound.get("type") in ("tun", "mixed") or "sniff_override_destination" in inbound:
                if inbound.get("sniff") is not True:
                    inbound["sniff"] = True
                    changed = True
                if inbound.get("sniff_override_destination") is not True:
                    inbound["sniff_override_destination"] = True
                    changed = True
    if changed:
        try:
            _atomic_write_json(config_path, cfg)
            return True
        except Exception:
            return False
    return False


def _launch_singbox_once(singbox_exe, config_path, timeout=15.0):
    global singbox_process
    with _singbox_lock:
        log_path = get_persistent_path("sing-box.log")
        log_file = None
        try:
            try:
                log_file = open(log_path, "wb")
            except OSError:
                log_file = None
            proc = subprocess.Popen(
                [singbox_exe, "run", "-c", config_path],
                cwd=os.path.dirname(singbox_exe) or None,
                stdout=subprocess.DEVNULL,
                stderr=log_file if log_file is not None else subprocess.DEVNULL,
                creationflags=_get_create_no_window_flag()
            )
        finally:
            if log_file is not None:
                try:
                    log_file.close()
                except Exception:
                    pass
        assign_singbox_to_job(proc)

        deadline = time.time() + timeout
        ready = False
        while time.time() < deadline:
            if proc.poll() is not None:
                break
            try:
                with socket.create_connection(("127.0.0.1", 1080), timeout=0.2):
                    time.sleep(0.1)
                    if proc.poll() is None:
                        ready = True
                    break
            except Exception:
                time.sleep(0.1)

        if not ready:
            err_detail = ""
            try:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=1.5)
                    except Exception:
                        proc.kill()
                if os.path.exists(log_path):
                    with open(log_path, "r", encoding="utf-8", errors="ignore") as rf:
                        err_detail = _strip_ansi(rf.read()).strip()[-800:]
            except Exception:
                pass
            singbox_process = None
            return False, err_detail

        singbox_process = proc
        return True, ""


def start_singbox_core(timeout=15.0):
    # Global TUN mode is the default when elevated (with gvisor/strict_route auto-fallback).
    # If UAC was declined, falls back cleanly to non-admin System Proxy mode on 127.0.0.1:1080.
    global active_use_tun, active_tun_stack, active_strict_route

    singbox_exe = resource_path("sing-box.exe")
    config_path = get_config_path()
    if not os.path.exists(singbox_exe) or not os.path.exists(config_path):
        raise RuntimeError("sing-box.exe or config.json not found")

    use_tun = bool(active_use_tun and is_admin())
    _ensure_config_matches_mode(config_path, use_tun)

    if use_tun and (active_tun_stack != "mixed" or not active_strict_route):
        _patch_tun_inbound_config(
            config_path,
            stack=active_tun_stack,
            strict_route=active_strict_route
        )

    last_err = ""
    attempts = 3 if use_tun else 2
    for _ in range(attempts):
        stop_singbox_core(kill_stray=True)
        ok, err_detail = _launch_singbox_once(singbox_exe, config_path, timeout=timeout)
        if ok:
            if use_tun:
                disable_win_system_proxy()
                if sys.platform == "win32":
                    try:
                        subprocess.run(
                            ["ipconfig", "/flushdns"],
                            capture_output=True,
                            timeout=5,
                            creationflags=_get_create_no_window_flag()
                        )
                    except Exception:
                        pass
            else:
                try:
                    enable_win_system_proxy(WIN_SYSTEM_PROXY_ADDR)
                except Exception as proxy_err:
                    stop_singbox_core(kill_stray=False)
                    raise RuntimeError(f"Failed to set Windows system proxy: {proxy_err}") from proxy_err
            return True
        last_err = err_detail

        if not use_tun:
            break

        fallback_applied = False
        if _is_tun_system_stack_error(err_detail):
            active_tun_stack = "gvisor"
            if _patch_tun_inbound_config(config_path, stack="gvisor"):
                fallback_applied = True
        elif _is_tun_strict_route_wfp_error(err_detail):
            active_strict_route = False
            if _patch_tun_inbound_config(config_path, strict_route=False):
                fallback_applied = True

        if not fallback_applied:
            break
        time.sleep(0.3)

    if use_tun:
        active_use_tun = False
        _ensure_config_matches_mode(config_path, False)
        stop_singbox_core(kill_stray=True)
        ok, err_detail = _launch_singbox_once(singbox_exe, config_path, timeout=timeout)
        if ok:
            try:
                enable_win_system_proxy(WIN_SYSTEM_PROXY_ADDR)
            except Exception as proxy_err:
                stop_singbox_core(kill_stray=False)
                raise RuntimeError(f"Failed to set Windows system proxy: {proxy_err}") from proxy_err
            return True
        last_err = err_detail

    raise RuntimeError(last_err or "sing-box failed to start or local port 1080 not ready")


def run_login_network_repair():
    """Native Python network residue cleanup (no batch/VBS/JScript/PowerShell scripts)."""
    try:
        stop_singbox_core(kill_stray=True)
        disable_win_system_proxy()
        if sys.platform == "win32":
            subprocess.run(
                ["ipconfig", "/flushdns"],
                capture_output=True,
                timeout=15,
                creationflags=_get_create_no_window_flag()
            )
            if is_admin() and _has_win_tun_adapter():
                subprocess.run(
                    ["netsh", "winhttp", "reset", "proxy"],
                    capture_output=True,
                    timeout=15,
                    creationflags=_get_create_no_window_flag()
                )
        return True, ""
    except Exception as e:
        return False, str(e)


def ensure_clean_network_before_login():
    global login_repair_done
    login_repair_done = True
    if not has_win_network_residue():
        return True, ""
    stop_singbox_core(kill_stray=True)
    return run_login_network_repair()


def cleanup_proxy_silent(final=False):
    global proxy_state, _shutdown_cleanup_done
    with _cleanup_lock:
        if final and _shutdown_cleanup_done:
            return
        if final:
            _shutdown_cleanup_done = True
        if proxy_state == 1 or (singbox_process is not None and singbox_process.poll() is None):
            try:
                stop_singbox_core(kill_stray=False)
            except Exception:
                pass
        else:
            disable_win_system_proxy()
        proxy_state = 0


def register_exit_handlers():
    # Windows GUI 进程收不到 SIGTERM/SIGINT（任务管理器结束为 TerminateProcess），
    # 异常退出由 Job Object 兜底；这里只覆盖 sys.exit / 正常退出路径
    atexit.register(cleanup_proxy_silent, True)


def set_general_proxy(show_success_msg=True):
    global proxy_state, config_ready, current_protocol
    if not config_ready and not os.path.exists(get_config_path()):
        messagebox.showinfo(get_text("app_title"), get_message("config_preparing"))
        return
    try:
        start_singbox_core()
        
        if show_success_msg:
            messagebox.showinfo("Information", get_message("vpn_setup_success"))
        btn_general_proxy.config(state="disabled")
        btn_close_proxy.config(state="normal")
        proxy_state = 1
    except Exception as e:
        proxy_state = 0
        try:
            btn_close_proxy.config(state="disabled")
            btn_general_proxy.config(state="normal")
        except Exception:
            pass
        messagebox.showerror("Error", f"{get_message('failed_proxy')}: {e}")

def close_proxy():
    global proxy_state
    try:
        stop_singbox_core(kill_stray=True)
        messagebox.showinfo("Information", get_message("vpn_closed"))
        btn_close_proxy.config(state="disabled")
        btn_general_proxy.config(state="normal")
        proxy_state = 0
    except Exception as e:
        messagebox.showerror("Error", f"{get_message('failed_close')}: {e}")

def on_closing():
    was_active = (proxy_state == 1) or (singbox_process is not None and singbox_process.poll() is None)
    cleanup_proxy_silent(final=True)
    if was_active:
        try:
            messagebox.showinfo("Information", get_message("vpn_temp_closed"))
        except Exception:
            pass
    window.destroy()

PROXY_PROBE_URLS = (
    "http://cp.cloudflare.com/generate_204",
    "http://www.gstatic.com/generate_204",
)
DIRECT_PROBE_URLS = (
    "http://connect.rom.miui.com/generate_204",
    "https://www.baidu.com",
)
WATCHDOG_FAIL_THRESHOLD = 4

def is_singbox_core_healthy():
    if singbox_process is None or singbox_process.poll() is not None:
        return False
    try:
        with socket.create_connection(("127.0.0.1", 1080), timeout=0.5):
            return True
    except Exception:
        return False

def check_proxy_connectivity():
    proxies = {'http': 'http://127.0.0.1:1080', 'https': 'http://127.0.0.1:1080'}
    try:
        with create_direct_session() as session:
            for probe_url in PROXY_PROBE_URLS:
                try:
                    if session.get(probe_url, proxies=proxies, timeout=5).status_code == 204:
                        return True
                except Exception:
                    continue
        return False
    except Exception:
        return False

def check_direct_connectivity():
    no_proxy = {"http": None, "https": None}
    try:
        with create_direct_session() as session:
            for probe_url in DIRECT_PROBE_URLS:
                try:
                    resp = session.get(probe_url, proxies=no_proxy, timeout=4, allow_redirects=False)
                    if 200 <= resp.status_code < 500:
                        return True
                except Exception:
                    continue
        return False
    except Exception:
        return False

def connection_watchdog_thread(uuid):
    global proxy_state, window, is_manual_switching, current_protocol
    global penalized_protocol, penalty_until

    fail_count = 0
    while True:
        time.sleep(10 if fail_count == 0 else 8)

        if is_manual_switching or proxy_state != 1:
            fail_count = 0
            continue

        if check_proxy_connectivity():
            fail_count = 0
            continue

        fail_count += 1
        if fail_count < WATCHDOG_FAIL_THRESHOLD:
            continue

        fail_count = 0
        if not check_direct_connectivity():
            continue

        fetch_subscription(uuid, from_watchdog=True)
        time.sleep(15)


def show_main_window(uuid):
    global window, btn_general_proxy, btn_close_proxy, chk_autostart
    global current_uuid, region_label, protocol_label, login_repair_done, _expired_notice_shown
    current_uuid = uuid
    _expired_notice_shown = False
    window = tk.Tk()
    window.title(get_text("app_title"))
    window.geometry("300x360")
    try:
        window.iconbitmap(resource_path("favicon.ico"))
    except Exception:
        pass
    window.protocol("WM_DELETE_WINDOW", on_closing)

    btn_general_proxy = tk.Button(window, text=get_text("open_vpn"), command=lambda: set_general_proxy(show_success_msg=True))
    btn_close_proxy = tk.Button(window, text=get_text("close_vpn"), command=close_proxy)

    if not config_ready and not os.path.exists(get_config_path()):
        btn_general_proxy.config(state="disabled")
    
    btn_close_proxy.config(state="disabled")
    
    btn_general_proxy.pack(pady=10)
    btn_close_proxy.pack(pady=10)

    chk_autostart = tk.BooleanVar()
    chk_autostart.set(load_autostart_state())
    tk.Checkbutton(window, text=get_text("autostart"), variable=chk_autostart, command=toggle_autostart).pack(pady=5)

    tk.Button(window, text=get_text("switch_region"), command=lambda: open_region_selector(uuid)).pack(pady=5)
    region_label = tk.Label(window, text="", font=("Arial", 9), fg="gray")
    region_label.pack(pady=2)
    
    protocol_label = tk.Label(window, text=f"{get_text('protocol_label')}: {get_text('protocol_auto')}", font=("Arial", 9, "bold"), fg="gray")
    protocol_label.pack(pady=2)

    fetch_subscription(uuid)
    window.after(1000, update_region_display)

    def check_update_async():
        def update_check():
            update_info = check_for_updates()
            if update_info:
                window.after(0, lambda: show_update_dialog(update_info))
        threading.Thread(target=update_check, daemon=True).start()
        
    window.after(3000, check_update_async)

    monitor_thread = threading.Thread(target=connection_watchdog_thread, args=(uuid,), daemon=True)
    monitor_thread.start()
    
    if len(sys.argv) > 1:
        try:
            if int(sys.argv[1]) == 1:
                global pending_autostart
                if config_ready:
                    set_general_proxy(show_success_msg=False)
                else:
                    pending_autostart = True
        except Exception:
            pass

    window.deiconify()
    window.attributes('-topmost', True)
    window.attributes('-topmost', False)
    window.mainloop()


def on_remember_changed(*args):
    if not chk_remember.get():
        remove_uuid_file()

def check_login():
    entered_uuid = entry_uuid.get().strip()
    try:
        response = post_api_with_failover("/login", {"code": entered_uuid}, timeouts=(6, 8))
        if response.status_code == 200:
            if chk_remember.get():
                save_uuid(entered_uuid)
            login_window.destroy()
            show_main_window(entered_uuid)
        else:
            if response.status_code in (400, 401, 404):
                remove_uuid_file()
            msg = get_message("invalid_code") if response.status_code in (400, 401, 404) else get_message("expired") if response.status_code == 403 else get_message("server_error")
            messagebox.showerror("Error", msg)
    except Exception as e:
        messagebox.showerror("Error", f"{get_message('connection_error')}: {e}")


def main():
    global login_window, entry_uuid, chk_remember
    ensure_single_instance()
    cleanup_stale_old_exe()
    register_exit_handlers()
    ensure_clean_network_before_login()

    login_window = tk.Tk()
    login_window.title(get_text("login_title"))
    login_window.geometry("300x200")
    try:
        login_window.iconbitmap(resource_path("favicon.ico"))
    except Exception:
        pass

    tk.Label(login_window, text=get_text("login_prompt")).pack(pady=10)
    entry_uuid = tk.Entry(login_window)
    entry_uuid.pack(pady=5)
    entry_uuid.bind("<Control-Key-a>", lambda event: entry_uuid.select_range(0, tk.END))

    menu = Menu(entry_uuid, tearoff=0)
    menu.add_command(label=get_text("copy"), command=lambda: login_window.clipboard_append(entry_uuid.selection_get()))
    menu.add_command(label=get_text("paste"), command=lambda: entry_uuid.insert(tk.INSERT, login_window.clipboard_get()))
    menu.add_command(label=get_text("select_all"), command=lambda: entry_uuid.select_range(0, tk.END))
    entry_uuid.bind("<Button-3>", lambda event: menu.post(event.x_root, event.y_root))

    chk_remember = tk.BooleanVar()
    tk.Checkbutton(login_window, text=get_text("auto_login"), variable=chk_remember).pack(pady=5)
    chk_remember.trace_add("write", on_remember_changed)
    tk.Button(login_window, text=get_text("login_button"), command=check_login).pack(pady=10)

    if saved_uuid := load_uuid():
        chk_remember.set(True)
        entry_uuid.insert(0, saved_uuid)
        check_login()

    login_window.mainloop()


if __name__ == "__main__":
    main()
