"""Moteur d'exécution sécurisé PowerShell, gestion UAC, rapports et config.

Module 100 % stdlib (sans dépendance GUI) pour être testable sur macOS/Linux/Windows.
"""

from __future__ import annotations

import codecs
import ctypes
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

FLAG_RE = re.compile(r"^-[A-Za-z][A-Za-z0-9_]*$")
REPORT_EXTS = {".html", ".htm", ".csv", ".json", ".zip", ".md", ".log"}
CONFIG_PATH = Path.home() / ".esn_toolkit_gui.json"
DEFAULT_CONFIG: dict[str, Any] = {
    "output_root": "",
    "toolkit_override": "",
    "ps_shell": "auto",
}


def _oem_encoding() -> str:
    """Page de code OEM réelle de la console Windows (repli cp850)."""
    if os.name == "nt":
        try:
            enc = f"cp{ctypes.windll.kernel32.GetOEMCP()}"
            codecs.lookup(enc)
            return enc
        except Exception:
            pass
    return "cp850"


OEM_ENCODING = _oem_encoding()


def get_toolkit_dir(override: str | None = None) -> Path:
    """Retourne la racine contenant les scripts PowerShell du toolkit."""
    # En .exe (onefile/onedir), seuls les scripts embarqués sont autorisés : la config utilisateur est ignorée.
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "toolkit"
    if override:
        candidate = Path(override).expanduser()
        if candidate.is_dir():
            return candidate.resolve()
    return Path(__file__).resolve().parent.parent


def get_default_output_root() -> Path:
    """Dossier persistant accessible en écriture même sans droits administrateur."""
    return Path.home() / "Documents" / "ESN-Toolkit"


def ensure_output_dirs(output_root: Path) -> None:
    """Crée l'arborescence de sortie ESN_TOOLKIT_ROOT."""
    root = Path(output_root)
    for sub in ("", "Reports", "Logs", "ZipIncidents"):
        (root / sub).mkdir(parents=True, exist_ok=True)


def safe_output_root(preferred: Path | None) -> tuple[Path, str | None]:
    """Crée le dossier de sortie avec repli (défaut puis %TEMP%) ; retourne (chemin, avertissement)."""
    candidates = [p for p in (preferred, get_default_output_root()) if p is not None]
    candidates.append(Path(tempfile.gettempdir()) / "ESN-Toolkit")
    failed: list[str] = []
    for cand in candidates:
        try:
            ensure_output_dirs(cand)
        except OSError as exc:
            failed.append(f"{cand} ({exc.strerror or exc})")
            continue
        warning = None
        if failed:
            warning = "Dossier de rapports inaccessible : " + " ; ".join(failed) + f". Repli sur : {cand}"
        return cand, warning
    raise OSError("Aucun dossier de rapports accessible : " + " ; ".join(failed))


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    """Charge la configuration utilisateur avec repli sûr sur les valeurs par défaut."""
    cfg = dict(DEFAULT_CONFIG)
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                for key in DEFAULT_CONFIG:
                    if key in loaded and isinstance(loaded[key], str):
                        cfg[key] = loaded[key]
        except (OSError, json.JSONDecodeError):
            pass
    if cfg["ps_shell"] not in ("auto", "powershell", "pwsh"):
        cfg["ps_shell"] = "auto"
    return cfg


def save_config(cfg: dict[str, Any], path: Path = CONFIG_PATH) -> None:
    """Sauvegarde la configuration utilisateur en UTF-8."""
    clean = {k: str(cfg.get(k, DEFAULT_CONFIG[k])) for k in DEFAULT_CONFIG}
    if clean["ps_shell"] not in ("auto", "powershell", "pwsh"):
        clean["ps_shell"] = "auto"
    path.write_text(json.dumps(clean, indent=2, ensure_ascii=False), encoding="utf-8")


def is_admin() -> bool:
    """Indique si le processus courant dispose des droits Administrateur Windows."""
    if os.name != "nt":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def request_elevation() -> tuple[bool, str]:
    """Relance l'application avec élévation UAC sous Windows uniquement."""
    if os.name != "nt":
        return False, "Élévation UAC disponible uniquement sous Windows."
    if getattr(sys, "frozen", False):
        params = subprocess.list2cmdline(sys.argv[1:])
    else:
        params = subprocess.list2cmdline([os.path.abspath(sys.argv[0]), *sys.argv[1:]])
    try:
        rc = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, params, None, 1
        )
    except Exception as exc:
        return False, str(exc)
    if rc <= 32:
        return False, f"Élévation UAC annulée ou refusée (code {rc})."
    return True, ""


def resolve_powershell(ps_shell: str = "auto") -> str:
    """Choisit l'exécutable PowerShell selon la préférence utilisateur et l'OS."""
    if ps_shell == "pwsh":
        return "pwsh"
    if ps_shell == "powershell":
        return "powershell.exe"
    if shutil.which("pwsh"):
        return "pwsh"
    return "powershell.exe" if os.name == "nt" else "pwsh"


def _validate_flag(flag: str) -> str:
    if not FLAG_RE.match(flag):
        raise ValueError(f"Drapeau PowerShell invalide : {flag!r}")
    return flag


def _validate_text(value: str, name: str) -> str:
    if any(ch in value for ch in ("\x00", "\r", "\n")):
        raise ValueError(f"Caractère interdit dans le paramètre {name!r}.")
    return value


def is_interactive_run(action: dict[str, Any], params: dict[str, Any] | None = None) -> bool:
    """Détecte si un appel PowerShell risque d'attendre une saisie Read-Host."""
    if action.get("interactive", False):
        return True
    values = params or {}
    script = str(action.get("script", ""))
    if (
        script == "Invoke-Migration.ps1"
        and str(values.get("Action", "")).strip().lower() == "restore"
        and not str(values.get("BackupDir", "")).strip()
    ):
        return True
    if (
        script == "Invoke-UserOffboarding.ps1"
        and not bool(values.get("Simulation", True))
        and not bool(values.get("Force", False))
    ):
        return True
    # ESN-Remediation.psm1 fait Read-Host (risque Medium/High) sans -Force ni -Simulation.
    if needs_strong_confirm(action, values) and not bool(values.get("Force", False)):
        return True
    return False


def needs_strong_confirm(action: dict[str, Any], params: dict[str, Any] | None = None) -> bool:
    """Vrai si Invoke-IncidentAnalysis va réellement modifier le poste (AutoFix/Fix hors Simulation)."""
    if action.get("script") != "Invoke-IncidentAnalysis.ps1":
        return False
    values = params or {}
    remediation = bool(values.get("AutoFix", False)) or bool(str(values.get("Fix", "")).strip())
    return remediation and not bool(values.get("Simulation", True))


def get_launcher_path(toolkit_dir: Path) -> Path:
    """Retourne le chemin vers ps_launcher.ps1 (utilisé pour les scripts avec bloc process {})."""
    for candidate in (
        Path(toolkit_dir) / "ps_launcher.ps1",
        Path(__file__).resolve().parent / "ps_launcher.ps1",
    ):
        if candidate.is_file():
            return candidate.resolve()
    raise ValueError("Lanceur PowerShell ps_launcher.ps1 introuvable.")


def _resolve_script_path(action: dict[str, Any], toolkit_dir: Path) -> Path:
    root = Path(toolkit_dir).resolve()
    rel_script = str(action.get("script", ""))
    script_path = (root / rel_script).resolve()
    if not script_path.is_relative_to(root):
        raise ValueError(f"Chemin de script hors du toolkit : {rel_script!r}")
    if script_path.suffix.lower() != ".ps1":
        raise ValueError(f"Extension non autorisée : {rel_script!r}")
    if not script_path.is_file():
        raise ValueError(f"Script introuvable : {script_path}")
    return script_path


def collect_validated_params(
    action: dict[str, Any],
    params: dict[str, Any] | None = None,
    output_root: Path | None = None,
) -> dict[str, Any]:
    """Valide et normalise les paramètres déclarés d'une action (switch / int / str + OutputPath)."""
    values = params or {}
    result: dict[str, Any] = {}

    for spec in action.get("params") or []:
        name = spec["name"]
        _validate_flag(spec["flag"])
        kind = spec.get("kind", "str")
        raw = values.get(name, spec.get("default", False if kind == "switch" else ""))

        if kind == "switch":
            if bool(raw):
                result[name] = True
        elif kind == "int":
            text = str(raw).strip()
            if not text:
                if spec.get("required"):
                    raise ValueError(f"Le paramètre {name} est obligatoire.")
                continue
            try:
                result[name] = int(text)
            except ValueError as exc:
                raise ValueError(f"Le paramètre {name} doit être un entier.") from exc
        else:
            text = _validate_text(str(raw).strip(), name)
            if not text:
                if spec.get("required"):
                    raise ValueError(f"Le paramètre {name} est obligatoire.")
                continue
            if text.startswith("-"):
                # PowerShell -File lirait la valeur comme un nom de paramètre.
                raise ValueError(f"La valeur de {name} ne doit pas commencer par « - ».")
            result[name] = text

    out_flag = action.get("output_path_flag")
    if out_flag and output_root is not None:
        _validate_flag(out_flag)
        result[out_flag.lstrip("-")] = str(Path(output_root) / "Reports")

    return result


def build_launcher_env(
    action: dict[str, Any],
    toolkit_dir: Path,
    params: dict[str, Any] | None = None,
    output_root: Path | None = None,
) -> dict[str, str]:
    """Variables d'environnement transmises à ps_launcher.ps1 pour les scripts pipeline."""
    if not action.get("pipeline_script"):
        return {}
    script_path = _resolve_script_path(action, toolkit_dir)
    validated = collect_validated_params(action, params=params, output_root=output_root)
    return {
        "ESN_GUI_SCRIPT": str(script_path),
        "ESN_GUI_PARAMS_JSON": json.dumps(validated, ensure_ascii=False),
    }


def build_command(
    action: dict[str, Any],
    toolkit_dir: Path,
    params: dict[str, Any] | None = None,
    ps_shell: str = "auto",
    output_root: Path | None = None,
) -> list[str]:
    """Construit une ligne de commande PowerShell -File sûre (zéro shell, zéro base64)."""
    script_path = _resolve_script_path(action, toolkit_dir)
    values = params or {}
    interactive = is_interactive_run(action, values)
    validated = collect_validated_params(action, params=values, output_root=output_root)

    ps_exe = resolve_powershell(ps_shell)
    cmd = [ps_exe, "-NoProfile"]
    if interactive:
        cmd.append("-NoExit")  # garde la console ouverte pour lire résultat/erreurs
    else:
        cmd.extend(["-NonInteractive", "-InputFormat", "None"])

    # -ExecutionPolicy Bypass s'applique uniquement à ce processus enfant (aucune modif système).
    if action.get("pipeline_script"):
        launcher = get_launcher_path(toolkit_dir)
        cmd.extend(["-ExecutionPolicy", "Bypass", "-File", str(launcher)])
        return cmd

    cmd.extend(["-ExecutionPolicy", "Bypass", "-File", str(script_path)])

    present_flags: set[str] = set()
    for arg in action.get("default_args") or []:
        arg_str = _validate_text(str(arg), "default_args")
        cmd.append(arg_str)
        if FLAG_RE.match(arg_str):
            present_flags.add(arg_str.lower())

    for name, val in validated.items():
        flag = _validate_flag(f"-{name}")
        if isinstance(val, bool):
            if val and flag.lower() not in present_flags:
                cmd.append(flag)
                present_flags.add(flag.lower())
        else:
            cmd.extend([flag, str(val)])

    return cmd


def decode_ps_line(raw: bytes, fallback: str | None = None) -> str:
    """Décode proprement une ligne PowerShell Windows (UTF-8 puis page de code OEM réelle)."""
    try:
        return raw.decode("utf-8").rstrip("\r\n")
    except UnicodeDecodeError:
        # Les pages OEM couvrent 256/256 octets : seul un fallback explicite évite un mauvais décodage silencieux.
        return raw.decode(fallback or OEM_ENCODING, errors="replace").rstrip("\r\n")


def classify_log_level(line: str) -> str:
    """Déduit le niveau de coloration d'une ligne de sortie PowerShell."""
    lower = line.lower()
    if any(w in lower for w in ("error", "erreur", "echec", "échec", "fail", "critical", "critique", "exception")):
        return "error"
    if any(w in lower for w in ("warning", "avertissement", "attention", "warn")):
        return "warning"
    if any(w in lower for w in ("success", "succès", "reussi", "réussi", "[ok]", "termine", "terminé", "✅")):
        return "success"
    return "output"


class ScriptRunner:
    """Exécute une action PowerShell dans un thread dédié avec flux de logs."""

    def __init__(self, log_queue: queue.Queue[dict[str, Any]]) -> None:
        self.log_queue = log_queue
        self._proc: subprocess.Popen[bytes] | None = None
        self._lock = threading.Lock()
        self._cancelled = False
        self.is_running = False

    def start(
        self,
        action: dict[str, Any],
        toolkit_dir: Path,
        output_root: Path,
        params: dict[str, Any] | None = None,
        ps_shell: str = "auto",
    ) -> tuple[bool, str]:
        """Valide la commande et démarre l'exécution asynchrone."""
        if self.is_running:
            return False, "Une action est déjà en cours d'exécution."
        try:
            cmd = build_command(
                action, toolkit_dir, params=params, ps_shell=ps_shell, output_root=output_root
            )
            extra_env = build_launcher_env(
                action, toolkit_dir, params=params, output_root=output_root
            )
        except ValueError as exc:
            self._emit("log", msg=f"❌  {exc}", level="error")
            return False, str(exc)

        try:
            ensure_output_dirs(output_root)
        except OSError as exc:
            msg = f"Dossier de rapports inaccessible ({output_root}) : {exc}"
            self._emit("log", msg=f"❌  {msg}", level="error")
            return False, msg
        interactive = is_interactive_run(action, params)
        self._cancelled = False
        self.is_running = True
        thread = threading.Thread(
            target=self._execute,
            args=(cmd, action, Path(toolkit_dir), Path(output_root), interactive, extra_env),
            daemon=True,
        )
        thread.start()
        return True, ""

    def stop(self) -> None:
        """Interrompt le processus en cours et tous ses enfants."""
        with self._lock:
            proc = self._proc
            self._cancelled = True
        if proc is None or proc.poll() is not None:
            return
        self._emit("log", msg="⛔  Arrêt demandé par l'utilisateur…", level="warning")
        if os.name == "nt":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            try:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    shell=False,
                    check=False,
                    creationflags=creationflags,
                )
            except OSError:
                pass
            if proc.poll() is None:
                proc.kill()
        else:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()

    def _execute(
        self,
        cmd: list[str],
        action: dict[str, Any],
        toolkit_dir: Path,
        output_root: Path,
        interactive: bool,
        extra_env: dict[str, str] | None = None,
    ) -> None:
        t0 = time.monotonic()
        env = os.environ.copy()
        env["ESN_TOOLKIT_ROOT"] = str(output_root)
        env["PYTHONIOENCODING"] = "utf-8"
        if extra_env:
            env.update(extra_env)

        self._emit("started", label=action["label"], interactive=interactive)
        self._emit("log", msg="═" * 64, level="separator")
        self._emit("log", msg=f"▶  {action['label']}  ({action['script']})", level="header")
        if interactive:
            self._emit(
                "log",
                msg="ℹ️  Console PowerShell interactive ouverte dans une fenêtre dédiée (fermez-la pour terminer).",
                level="info",
            )

        kwargs: dict[str, Any] = {
            "shell": False,
            "cwd": str(toolkit_dir),
            "env": env,
        }
        if interactive:
            kwargs["stdout"] = None
            kwargs["stderr"] = None
            if os.name == "nt":
                kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        else:
            kwargs["stdin"] = subprocess.DEVNULL
            kwargs["stdout"] = subprocess.PIPE
            kwargs["stderr"] = subprocess.STDOUT
            if os.name == "nt":
                kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        returncode: int | None = None
        proc: subprocess.Popen[bytes] | None = None
        try:
            proc = subprocess.Popen(cmd, **kwargs)
            with self._lock:
                self._proc = proc

            if not interactive and proc.stdout is not None:
                for raw_line in iter(proc.stdout.readline, b""):
                    line = decode_ps_line(raw_line)
                    if line:
                        self._emit("log", msg=line, level=classify_log_level(line))

            returncode = proc.wait()
            elapsed = time.monotonic() - t0
            self._emit("log", msg="─" * 64, level="separator")
            if self._cancelled:
                self._emit("log", msg=f"⛔  Action annulée ({elapsed:.1f}s).", level="warning")
            elif returncode == 0:
                self._emit("log", msg=f"✅  Terminé avec succès ({elapsed:.1f}s).", level="success")
            else:
                self._emit(
                    "log",
                    msg=f"⚠️  Terminé avec le code {returncode} ({elapsed:.1f}s).",
                    level="warning",
                )
        except FileNotFoundError:
            self._emit(
                "log",
                msg=f"❌  Exécutable PowerShell introuvable : {cmd[0]}",
                level="error",
            )
        except Exception as exc:
            self._emit("log", msg=f"❌  Erreur d'exécution : {exc}", level="error")
        finally:
            if proc is not None and proc.stdout is not None:
                proc.stdout.close()
            with self._lock:
                self._proc = None
            self.is_running = False
            self._emit("done", returncode=returncode, cancelled=self._cancelled)

    def _emit(self, event_type: str, **payload: Any) -> None:
        payload["type"] = event_type
        self.log_queue.put(payload)


def list_reports(
    output_root: Path,
    toolkit_dir: Path | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    """Liste les rapports/logs/ZIP générés, triés du plus récent au plus ancien."""
    roots: list[Path] = [
        Path(output_root) / "Reports",
        Path(output_root) / "ZipIncidents",
        Path(output_root) / "Logs",
    ]
    if toolkit_dir is not None:
        roots.append(Path(toolkit_dir) / "Reports")
    if os.name == "nt":
        sys_root = Path(os.environ.get("SystemDrive", "C:") + "\\ESN-Toolkit\\Reports")
        roots.append(sys_root)

    seen: set[Path] = set()
    items: list[dict[str, Any]] = []
    for folder in roots:
        if not folder.is_dir():
            continue
        for entry in folder.rglob("*"):
            if not entry.is_file() or entry.suffix.lower() not in REPORT_EXTS:
                continue
            resolved = entry.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            try:
                stat = entry.stat()
            except OSError:
                continue
            items.append(
                {
                    "path": resolved,
                    "name": entry.name,
                    "ext": entry.suffix.lower(),
                    "size_bytes": stat.st_size,
                    "mtime": stat.st_mtime,
                }
            )
    items.sort(key=lambda item: item["mtime"], reverse=True)
    return items[:limit]


def open_path(path: Path) -> tuple[bool, str]:
    """Ouvre un fichier ou dossier avec l'application par défaut de l'OS."""
    target = Path(path)
    if not target.exists():
        return False, f"Chemin introuvable : {target}"
    try:
        if os.name == "nt":
            os.startfile(str(target))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target)])
    except Exception as exc:
        return False, str(exc)
    return True, ""
