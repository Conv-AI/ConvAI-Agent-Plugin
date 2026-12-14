"""Connect a Windows Codex session to the selected UE 5.8 or 5.9 editor."""
import argparse
from contextlib import closing, contextmanager, nullcontext
import ctypes
from ctypes import wintypes
import errno
from functools import cached_property
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
import zipfile

PLUGINS = ("ConvAI", "ModelContextProtocol", "AllToolsets")
LOOPBACK = "127.0.0.1"
SKILL = "/ConvAI/Skills/ConvaiQuickStart.ConvaiQuickStart_C"
SUPPORTED_ENGINES = ("5.8", "5.9")
PINNED_ENGINE = "5.8"
ASSET = "Convai-UE5.8.zip"
SDK_RELEASE = "4.0.0-beta.34"
REPO = "Conv-AI/Convai-UnrealEngine-SDK-V4"
RELEASES = f"https://github.com/{REPO}/releases"
RELEASE = f"{RELEASES}/download/{SDK_RELEASE}/"
FAB = "https://www.fab.com/listings/ba3145af-d2ef-434a-8bc3-f3fa1dfe7d5c"
DIGEST = "4c9da63550173b7c48fbd9a41eaa0e0cbf0776aefa0a157c23f2b2d147437cd3"
REPAIR_TITLE = "Convai MetaHuman Animations"


def repair_window_open(pid):
    """Recognize this project's legacy Slate prompt on the current Windows desktop."""
    if os.name != "nt" or not pid:
        return False
    user32 = ctypes.windll.user32
    find = user32.FindWindowExW
    find.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    find.restype = wintypes.HWND
    get_owner = user32.GetWindowThreadProcessId
    get_owner.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    get_owner.restype = wintypes.DWORD
    window = None
    while window := find(None, window, "UnrealWindow", REPAIR_TITLE):
        owner = wintypes.DWORD()
        if get_owner(window, ctypes.byref(owner)) and owner.value == pid:
            return True
    return False


def prompt_directory(project):
    return project.parent / "Saved/ConvaiEditor/RetargetPose"


def marker_matches_project(marker, project):
    try:
        owner = Path(marker.read_text(encoding="utf-8-sig").strip())
    except FileNotFoundError:
        return False
    return owner.is_absolute() and owner == project


def animation_repair_prompt(project, pid):
    """Return the current editor's one-use prompt token from the SDK."""
    if not pid:
        return None
    candidates = []
    for marker in prompt_directory(project).glob(f"{pid}-*.pending"):
        token = marker.stem.partition("-")[2]
        if not re.fullmatch(r"[0-9a-f]{32}", token):
            continue
        if marker_matches_project(marker, project):
            candidates.append(token)
    return candidates[0] if len(candidates) == 1 else None


def pending_editor_decision(pid, project):
    if animation_repair_prompt(project, pid) or repair_window_open(pid):
        return (f'Editor PID {pid} is waiting at "{REPAIR_TITLE}". Unless explicitly decided for this run and installation, ask the user to choose Yes '
                'to update the animation assets, No to defer this time, or to leave the dialog open. '
                'Use status and answer-animation-repair with the current token for a supported choice. Reconnect after the dialog closes.')
    return None


def answer_animation_repair(project, token, choice):
    if choice not in ("yes", "no"):
        raise ValueError("Choose yes or no for this occurrence.")
    editor = chosen(project)
    if not editor or not token or not re.fullmatch(r"[0-9a-f]{32}", token):
        raise ValueError("Pass the open project and the exact animationRepairPrompt token from status.")
    pid = editor["pid"]
    base = prompt_directory(project) / f"{pid}-{token}"
    pending = base.with_suffix(".pending")
    repair = choice == "yes"
    request = base.with_suffix(".accept" if repair else ".decline")
    ack = base.with_suffix(".repaired" if repair else ".declined")
    progress = base.with_suffix(".repairing")
    if not ack.exists() and not request.exists() and not (repair and progress.exists()):
        if animation_repair_prompt(project, pid) != token:
            raise ValueError("This prompt is no longer pending in the selected editor. Check status again.")
        if repair and not marker_matches_project(base.with_suffix(".can-accept"), project):
            raise ValueError("This running SDK supports Yes only in the native dialog. The prompt is still open.")
        try:
            pending.rename(request)
        except FileNotFoundError:
            if not (request.exists() or ack.exists() or (repair and progress.exists())):
                raise ValueError("The dialog changed before the answer was submitted. Check status again.") from None
    result = {"project": str(project), "pid": pid, "prompt": token}
    deadline = time.monotonic() + 12
    while not ack.exists():
        if time.monotonic() >= deadline:
            if repair and marker_matches_project(progress, project):
                return {**result, "result": "repairing", "next": "Repeat the same command to read the saved counts."}
            raise ValueError("The SDK has not acknowledged this answer. Check the selected editor before retrying.")
        time.sleep(0.1)
    if repair:
        counts = json.loads(ack.read_text(encoding="utf-8-sig"))
        if not isinstance(counts, dict) or not all(type(counts.get(k)) is int and counts[k] >= 0
                                                   for k in ("fixed", "failed", "checked")):
            raise ValueError("The SDK repair report has invalid counts.")
        if counts["fixed"] + counts["failed"] > counts["checked"]:
            raise ValueError("The SDK repair report has inconsistent counts.")
        result.update(result="partial" if counts["failed"] else "repaired",
                      fixed=counts["fixed"], failed=counts["failed"], checked=counts["checked"])
    else:
        if not marker_matches_project(ack, project):
            raise ValueError("The SDK decline acknowledgment belongs to another project.")
        result["result"] = "declined"
    ack.unlink(missing_ok=True)
    return result


def decline_animation_repair(project, token):
    return answer_animation_repair(project, token, "no")


def powershell(code):
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                             "$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new(); " + code],
                            check=True, capture_output=True, encoding="utf-8")
    return result.stdout.strip()


@contextmanager
def setup_lock(project):
    """Serialize setup of one project across concurrent local chats."""
    key = hashlib.sha256(os.path.normcase(str(project)).encode()).hexdigest()
    kernel = ctypes.windll.kernel32
    create_mutex = kernel.CreateMutexW
    create_mutex.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    create_mutex.restype = wintypes.HANDLE
    handle = create_mutex(None, False, "Local\\ConvaiUnrealSetup_" + key)
    if not handle:
        raise ctypes.WinError()
    handle = wintypes.HANDLE(handle)
    try:
        if kernel.WaitForSingleObject(handle, 0) not in (0, 0x80):
            raise ValueError("Setup for this project is already running. Wait for it, then check status.")
        try:
            yield
        finally:
            kernel.ReleaseMutex(handle)
    finally:
        kernel.CloseHandle(handle)


def argv(command):
    split = ctypes.windll.shell32.CommandLineToArgvW
    split.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    split.restype = ctypes.POINTER(wintypes.LPWSTR)
    count = ctypes.c_int()
    ptr = split(command, ctypes.byref(count))
    if not ptr:
        raise RuntimeError("Cannot read editor arguments.")
    try:
        return list(ptr[:count.value])
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(ptr, ctypes.c_void_p))


def editors():
    data = powershell("ConvertTo-Json -Compress -InputObject @(Get-CimInstance Win32_Process "
                      "-Filter \"Name='UnrealEditor.exe' OR Name='UnrealEditor-Cmd.exe'\" "
                      "| Select-Object ProcessId,CommandLine)")
    instances = []
    for row in json.loads(data):
        if not row["CommandLine"]:
            raise RuntimeError("Cannot verify a running editor's project. Request process inspection access.")
        args = argv(row["CommandLine"])
        if any(a.lower() in ("-game", "-server") or a.lower().startswith("-run=") for a in args):
            continue
        project = next((Path(a) for a in args if a.lower().endswith(".uproject")), None)
        if project is None or not project.is_absolute():
            instances.append({"pid": row["ProcessId"], "project": None})
        else:
            instance = {"pid": row["ProcessId"], "project": str(project.resolve())}
            for arg in args:
                match = re.fullmatch(r"-ModelContextProtocolPort=(\d+)", arg, re.I)
                if match and 0 < int(match[1]) <= 65535:
                    instance["launchPort"] = int(match[1])
            instances.append(instance)
    return instances


def launcher_engine(association):
    """Some Launcher installations have no per-version registry key."""
    manifest = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Epic/UnrealEngineLauncher/LauncherInstalled.dat"
    try:
        data = json.loads(manifest.read_bytes())
    except (OSError, ValueError):
        return None
    entries = data.get("InstallationList") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return None
    roots = set()
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("AppName") != f"UE_{association}":
            continue
        location = entry.get("InstallLocation")
        if isinstance(location, str) and Path(location).is_absolute() and not location.startswith(("\\\\", "//")):
            roots.add(Path(location))
    return next(iter(roots)) if len(roots) == 1 else None


def register_engine(association):
    import winreg

    if association in SUPPORTED_ENGINES:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\EpicGames\Unreal Engine\{association}") as key:
                return Path(winreg.QueryValueEx(key, "InstalledDirectory")[0])
        except FileNotFoundError:
            root = launcher_engine(association)
            if root is None:
                raise ValueError(f"Could not find a unique UE {association} installation. Specify --engine.") from None
            return root
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"SOFTWARE\Epic Games\Unreal Engine\Builds") as key:
        return Path(winreg.QueryValueEx(key, association)[0])


def selected_engine(project, override):
    desc = json.loads(project.read_text(encoding="utf-8-sig"))
    return resolve_engine(desc.get("EngineAssociation", ""), override)


def resolve_engine(association, override):
    if re.fullmatch(r"\d+\.\d+", association) and association not in SUPPORTED_ENGINES:
        raise ValueError("This project targets UE " + association + ". Preserve its engine association.")
    root = Path(override) if override else register_engine(association)
    version = json.loads((root / "Engine/Build/Build.version").read_text(encoding="utf-8-sig"))
    exe = root / "Engine/Binaries/Win64/UnrealEditor.exe"
    actual = f"{version['MajorVersion']}.{version['MinorVersion']}"
    if association in SUPPORTED_ENGINES and association != actual:
        raise ValueError(f"This project targets UE {association}, but the selected engine is {actual}.")
    if actual not in SUPPORTED_ENGINES or not exe.is_file():
        raise ValueError("Select an installed Windows UE 5.8 or 5.9 editor.")
    return root, exe, actual


def plugin_descriptors(roots):
    for directory in roots:
        for parent, dirs, files in os.walk(directory):
            descriptors = [name for name in files if name.lower().endswith(".uplugin")]
            if descriptors:
                dirs.clear()
                for name in descriptors:
                    yield Path(parent, name)
            else:
                dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("Intermediate", "Binaries", "Saved")]


def sdk(project, engine):
    roots = (project.parent / "Plugins", engine / "Engine/Plugins")
    return next((p.parent for p in plugin_descriptors(roots) if p.name.lower() == "convai.uplugin"), None)


def read_plugin(path):
    # UE accepts trailing commas in shipped descriptors. Preserve punctuation inside strings.
    text = path.read_text(encoding="utf-8-sig")
    tokens = r'"(?:[^"\\]|\\.)*"|,(?=\s*[}\]])'
    return json.loads(re.sub(tokens, lambda m: "" if m[0] == "," else m[0], text))


def enable_references(descriptor, project, engine, names):
    requested = {}
    for name in names:
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", name) or name.endswith(".uplugin"):
            raise ValueError(f"Use the plugin descriptor's base name: {name!r}")
        requested[name.casefold()] = name
    roots = [project.parent / "Plugins"]
    roots.extend(project.parent / d for d in descriptor.get("AdditionalPluginDirectories", []))
    roots.append(engine / "Engine/Plugins")
    found = {}
    for path in plugin_descriptors(roots):
        key = path.stem.casefold()
        if key in requested and key not in found:
            metadata = read_plugin(path)
            if not isinstance(metadata, dict) or not isinstance(metadata.get("FileVersion"), int):
                raise ValueError(f"Invalid plugin descriptor: {path}")
            found[key] = path.stem
            if len(found) == len(requested):
                break
    missing = [name for key, name in requested.items() if key not in found]
    if missing:
        raise ValueError("Plugin descriptor not found: " + ", ".join(missing))
    refs = descriptor.setdefault("Plugins", [])
    changed = []
    for key in requested:
        matches = [r for r in refs if r["Name"].casefold() == key]
        if not matches:
            refs.append({"Name": found[key], "Enabled": True})
            changed.append(found[key])
        elif any(ref.get("Enabled") is not True for ref in matches):
            for ref in matches:
                ref["Enabled"] = True
            changed.append(found[key])
    return changed


def write_descriptor(project, descriptor, before=None):
    encoding = "utf-8-sig" if before and before.startswith(b"\xef\xbb\xbf") else "utf-8"
    fd, temp = tempfile.mkstemp(dir=project.parent, prefix=".convai-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding=encoding) as out:
            json.dump(descriptor, out, indent=2, ensure_ascii=False)
            out.write("\n")
        if before is None:
            if os.name == "nt":
                os.rename(temp, project)  # Windows fails if the destination already exists.
            else:
                os.link(temp, project)
        else:
            if project.read_bytes() != before:
                raise ValueError("Project descriptor changed during setup. Read it again before retrying.")
            os.replace(temp, project)
    finally:
        Path(temp).unlink(missing_ok=True)


def create(project, names=(), engine_override=None, engine_version=None):
    if project.exists() or (project.parent.exists() and any(project.parent.iterdir())):
        raise ValueError("Choose an empty destination or select the existing .uproject.")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", project.stem):
        raise ValueError("Use letters, digits and underscores for the Unreal project name.")
    association = engine_version or "5.8"
    if engine_override or names:
        requested = engine_version or ("" if engine_override else association)
        engine, _, association = resolve_engine(requested, engine_override)
    descriptor = {"FileVersion": 3, "EngineAssociation": association,
                  "Plugins": [{"Name": name, "Enabled": True} for name in PLUGINS]}
    if names:
        enable_references(descriptor, project, engine, names)
    project.parent.mkdir(parents=True, exist_ok=True)
    write_descriptor(project, descriptor)
    return {"created": str(project)}


def github_package(engine_version):
    """Find the newest public binary for this engine. No credentials or project data are sent."""
    name = f"Convai-UE{engine_version}.zip"
    page = 1
    while True:
        url = f"https://api.github.com/repos/{REPO}/releases?per_page=30&page={page}"
        with urllib.request.urlopen(url, timeout=20) as response:
            releases = json.load(response)
            more = 'rel="next"' in response.headers.get("Link", "")
        if not isinstance(releases, list):
            raise ValueError("Unexpected GitHub release response.")
        for release in releases:
            tag = release.get("tag_name", "")
            if release.get("draft") or release.get("prerelease") or not re.fullmatch(r"v?\d[\w.-]*", tag):
                continue
            for asset in release.get("assets", []):
                if asset.get("name") != name or asset.get("state") != "uploaded":
                    continue
                digest = asset.get("digest") or ""
                if not re.fullmatch("sha256:[0-9a-f]{64}", digest):
                    raise ValueError(f"GitHub has no verified digest for {tag}/{name}.")
                return {"release": tag, "asset": name, "sha256": digest[7:],
                        "url": f"{RELEASES}/download/{tag}/{name}"}
        if not more:
            return None
        page += 1


def install(project, engine_version, local_archive=None, *, github=None):
    if not github and engine_version != PINNED_ENGINE:
        raise ValueError(f"No verified public SDK archive is configured for UE {engine_version}. "
                         "Install a Convai SDK built for this engine in the project or engine Plugins directory, then run status.")
    if github:
        package = github_package(engine_version)
        if not package or package["release"] != github:
            raise ValueError("The selected GitHub release is unavailable or changed. Check sdk-options again.")
    else:
        package = {"asset": ASSET, "url": RELEASE + ASSET, "sha256": DIGEST, "release": SDK_RELEASE}
    plugins = project.parent / "Plugins"
    plugins.mkdir(exist_ok=True)
    dest = plugins / "ConvAI"
    if dest.exists():
        raise ValueError("Existing project plugin requires review before upgrade.")
    with tempfile.TemporaryDirectory(dir=plugins, prefix=".convai-install-") as staging:
        staging = Path(staging)
        archive = staging / package["asset"]
        source = local_archive.open("rb") if local_archive else urllib.request.urlopen(package["url"], timeout=90)
        with source as src, archive.open("xb") as out:
            digest = hashlib.sha256()
            for block in iter(lambda: src.read(1024 * 1024), b""):
                digest.update(block)
                out.write(block)
        if digest.hexdigest() != package["sha256"]:
            raise ValueError("SDK archive digest mismatch.")
        payload = staging / "payload"
        with zipfile.ZipFile(archive) as bundle:
            descriptors = [PurePosixPath(n) for n in bundle.namelist() if PurePosixPath(n).name.lower() == "convai.uplugin"]
            if len(descriptors) != 1:
                raise ValueError("Unexpected release archive layout.")
            root = descriptors[0].parent
            for info in bundle.infolist():
                path = PurePosixPath(info.filename)
                if not path.is_relative_to(root) or info.is_dir():
                    continue
                relative = path.relative_to(root)
                target = (payload / relative).resolve()
                if not target.is_relative_to(payload) or any(":" in part or "\\" in part for part in relative.parts):
                    raise ValueError("Invalid SDK archive path.")
                target.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(info) as src, target.open("xb") as out:
                    shutil.copyfileobj(src, out)
        if not (payload / "Content/Skills/ConvaiQuickStart.uasset").is_file():
            raise ValueError("SDK archive has no QuickStart.")
        if github:
            descriptor = read_plugin(payload / "ConvAI.uplugin")
            if ".".join(descriptor.get("EngineVersion", "").split(".")[:2]) != engine_version:
                raise ValueError("Downloaded SDK targets a different Unreal version.")
            for binary in ("UnrealEditor-Convai.dll", "UnrealEditor.modules"):
                if not (payload / "Binaries/Win64" / binary).is_file():
                    raise ValueError("The downloaded SDK lacks Windows editor binaries.")
        payload.rename(dest)
    return {"installed": str(dest), "release": package["release"]}


def addresses(pid):
    data = powershell("ConvertTo-Json -Compress -InputObject @(Get-NetTCPConnection -State Listen "
                      "| Where-Object {$_.OwningProcess -eq " + str(int(pid)) +
                      " -and $_.LocalAddress -eq [Net.IPAddress]::Loopback.IPAddressToString} "
                      "| Select-Object -ExpandProperty LocalPort)")
    return set(json.loads(data))


def ports(project):
    log = project.parent / "Saved/Logs" / (project.stem + ".log")
    if log.is_file():
        with log.open("rb") as src:
            candidates = [int(match[1]) for line in src
                          if (match := re.search(rb"Starting MCP server on port (\d+)", line))]
        return list(dict.fromkeys(reversed(candidates)))
    return []


def codex_endpoint(project):
    """Read Epic's project-scoped unreal-mcp entry, when configured by the SDK."""
    config = project.parent / ".codex/config.toml"
    if not config.is_file():
        return None
    if not config.resolve().is_relative_to(project.parent):
        raise ValueError("The project's Codex configuration resolves outside the project.")
    try:
        import tomllib
    except ImportError:
        raise ValueError("Use Python 3.11+ or the bundled Unreal Python to read the project's Codex configuration.")
    servers = tomllib.loads(config.read_text(encoding="utf-8-sig")).get("mcp_servers", {})
    if not isinstance(servers, dict):
        raise ValueError("The project's Codex mcp_servers setting must be a TOML table.")
    entry = servers.get("unreal-mcp")
    if entry is None:
        return None
    url = entry.get("url", "") if isinstance(entry, dict) else ""
    match = re.fullmatch(r"http://127\.0\.0\.1:(\d{1,5})(/[^\s?#]*)", url) if isinstance(url, str) else None
    if not match or not 0 < int(match[1]) <= 65535:
        raise ValueError("The project's unreal-mcp entry must specify the SDK's loopback HTTP port and path.")
    return int(match[1]), match[2]


def editor_progress(project, now=None):
    """Return recent compilation activity without exposing raw log contents."""
    import datetime
    log = project.parent / "Saved/Logs" / (project.stem + ".log")
    if not log.is_file() or log.resolve() != log:
        return None
    try:
        with log.open("rb") as stream:
            stream.seek(max(0, os.fstat(stream.fileno()).st_size - 65536))
            recent = stream.read(65536).decode("utf-8", errors="replace").splitlines()
    except OSError:
        return None
    now = time.time() if now is None else now
    for line in reversed(recent):
        match = re.match(r"^\[(\d{4}\.\d\d\.\d\d-\d\d\.\d\d\.\d\d:\d{3})\]\[\s*\d+\](Log\w+): (?:Display: )?(.+)", line)
        if not match:
            continue
        try:
            stamp = datetime.datetime.strptime(match[1], "%Y.%m.%d-%H.%M.%S:%f").replace(tzinfo=datetime.timezone.utc)
        except ValueError:
            continue
        age = now - stamp.timestamp()
        if age > 120:
            break
        if age < -5:
            continue
        category, detail = match[2], match[3]
        if category in {"LogStaticMesh", "LogSkeletalMesh", "LogTexture", "LogAnimationCompression", "LogShaderCompilers", "LogMeshUtilities"} and re.search(r"\b(building|built|compil(?:e|ed|ing)|storing compressed|waiting for|clustering|encod(?:e|ing))\b", detail, re.I):
            return {"activity": "preparing Unreal assets", "lastProgressUtc": stamp.isoformat()}
    return None


def can_wait_for_editor(project, deadline, allow_progress=True):
    now = time.monotonic()
    return now < deadline or (allow_progress and now < deadline + 1800 and bool(editor_progress(project)))


def wait_native_setup(project, process, request, deadline):
    log = project.parent / "Saved/Logs" / (project.stem + ".log")
    marker = f"ConvaiMcp: Codex transport {request} ".encode()
    offset = 0
    identity = None
    while can_wait_for_editor(project, deadline):
        if process.poll() is not None:
            raise ValueError("Editor exited during native Codex setup. Inspect the selected project's startup log.")
        if waiting := pending_editor_decision(process.pid, project):
            raise ValueError(waiting)
        if log.is_file():
            with log.open("rb") as stream:
                stat = os.fstat(stream.fileno())
                if stat.st_ino != identity or stat.st_size < offset:
                    offset = 0
                identity = stat.st_ino
                stream.seek(offset)
                for line in stream:
                    if not line.endswith(b"\n"):
                        break
                    offset += len(line)
                    if marker in line:
                        outcome = line.partition(marker)[2].decode("utf-8", errors="replace").strip()
                        if outcome == "configured.":
                            endpoint = codex_endpoint(project)
                            if endpoint is None:
                                raise ValueError("Native setup did not produce the project's unreal-mcp client entry.")
                            return endpoint
                        if outcome.startswith("failed:"):
                            raise ValueError("Native Codex setup " + outcome)
        time.sleep(1)
    raise ValueError("The selected editor did not confirm native Codex setup. Review the project's startup log.")


class Mcp:
    def __init__(self, port, path="/mcp"):
        self.port = port
        self.path = path
        self.headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        self.seq = 0
        hello = self.rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                        "clientInfo": {"name": "convai-unreal-setup", "version": "1"}})
        self.headers["MCP-Protocol-Version"] = hello["protocolVersion"]
        self.rpc("notifications/initialized", {}, notify=True)

    def rpc(self, method, params, notify=False):
        self.seq += 1
        data = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notify:
            data["id"] = self.seq
        conn = http.client.HTTPConnection(LOOPBACK, self.port, timeout=30)
        try:
            conn.request("POST", self.path, json.dumps(data), self.headers)
            response = conn.getresponse()
            if response.status not in (200, 202, 204):
                raise ConnectionError(f"MCP HTTP {response.status}")
            session = response.getheader("Mcp-Session-Id")
            if session:
                self.headers["Mcp-Session-Id"] = session
            raw = response.read().decode("utf-8")
            if notify:
                return None
            if not raw.lstrip().startswith("{"):
                raw = next((line[5:].strip() for line in raw.splitlines() if line.startswith("data:")), "")
            result = json.loads(raw)
            if result.get("id") != self.seq or "error" in result:
                raise ValueError("Editor rejected MCP request: " + str(result.get("error", "ID mismatch")))
            return result["result"]
        finally:
            conn.close()

    def tool(self, name, arguments):
        result = self.rpc("tools/call", {"name": name, "arguments": arguments})
        if result.get("isError"):
            raise ValueError(str(result.get("content")))
        return result["content"]

    @cached_property
    def tool_names(self):
        return {tool["name"] for tool in self.rpc("tools/list", {})["tools"]}

    def agent_skills(self, paths=()):
        method = "GetSkills" if paths else "ListSkills"
        params = {"skillPaths": list(paths)} if paths else {}
        if "call_tool" in self.tool_names:
            result = self.tool("call_tool", {"toolset_name": "ToolsetRegistry.AgentSkillToolset",
                                             "tool_name": method, "arguments": params})
        else:
            readers = [name for name in self.tool_names
                       if name.lower().endswith(method.lower()) and "agentskill" in name.lower()]
            if len(readers) != 1:
                raise ValueError(f"The selected editor does not advertise a unique AgentSkillToolset.{method}.")
            result = self.tool(readers[0], params)
        for entry in result:
            if entry.get("type") == "text":
                values = json.loads(entry["text"]).get("returnValue")
                if isinstance(values, dict):
                    missing = [path for path in paths if not values.get(path, {}).get("instructions")]
                    if missing:
                        raise ValueError("No live instructions found for " + ", ".join(missing))
                    return values
        raise ValueError(f"AgentSkillToolset.{method} did not return a skill map.")

    def close(self):
        if "Mcp-Session-Id" not in self.headers:
            return
        conn = http.client.HTTPConnection(LOOPBACK, self.port, timeout=3)
        try:
            conn.request("DELETE", self.path, headers=self.headers)
            conn.getresponse().read()
        except (OSError, http.client.HTTPException):
            pass
        finally:
            conn.close()


def chosen(project):
    rows = editors()
    matches = [r for r in rows if r["project"] and Path(r["project"]) == project]
    if len(matches) > 1:
        raise ValueError("Multiple editor processes opened this project. Resolve the duplicate first.")
    if not matches and any(r["project"] is None for r in rows):
        raise ValueError("An editor has an unresolved project. Identify it before launching another instance.")
    return matches[0] if matches else None


def free_port():
    with socket.socket() as sock:
        sock.bind((LOOPBACK, 0))
        return sock.getsockname()[1]


def port_available(port):
    with socket.socket() as sock:
        if os.name == "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind((LOOPBACK, port))
        except OSError as error:
            if error.errno in (errno.EADDRINUSE, errno.EACCES, 10048, 10013):
                return False
            raise
        return True


def automatic_port(project):
    settings = project.parent / "Saved/Config/WindowsEditor/EditorPerProjectUserSettings.ini"
    if not settings.is_file() or not settings.resolve().is_relative_to(project.parent):
        return None
    data = settings.read_bytes()
    encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    in_transport = False
    for line in data.decode(encoding, errors="replace").splitlines():
        line = line.strip()
        if line.startswith("["):
            in_transport = line.casefold() == "[convaimcptransport]"
        elif in_transport and (match := re.fullmatch(r"AutomaticPort\s*=\s*(\d{1,5})", line, re.I)):
            return int(match[1])
    return None


def replacement_port(old):
    # The native transaction only alters the original port digits, preserving every other TOML byte.
    digits = len(str(old))
    candidate = free_port()
    if candidate != old and len(str(candidate)) == digits:
        return candidate
    low = 10 ** (digits - 1)
    high = min(10 ** digits - 1, 65535)
    for _ in range(32):
        candidate = low + secrets.randbelow(high - low + 1)
        if candidate != old and port_available(candidate):
            return candidate
    raise ValueError("No available loopback port was found for this project's automatic endpoint.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("list", "create", "enable-plugins", "sdk-options", "install-sdk", "status", "setup-codex",
                                           "connect", "skills", "call", "answer-animation-repair", "decline-animation-repair"))
    parser.add_argument("project", nargs="?")
    parser.add_argument("tool", nargs="?")
    parser.add_argument("--engine")
    parser.add_argument("--engine-version", choices=SUPPORTED_ENGINES,
                        help="create only: project engine version (defaults to the selected installation or 5.8)")
    parser.add_argument("--cloud-avatars", action="store_true", help="require the SDK's Cloud Avatars editor module")
    parser.add_argument("--require-release", action="store_true", help=f"require SDK release {SDK_RELEASE}")
    parser.add_argument("--archive", type=Path, help="install-sdk only: verify and install a cached release ZIP")
    parser.add_argument("--github", metavar="TAG", help="install-sdk only: install the GitHub release chosen from sdk-options")
    parser.add_argument("--port", type=int, help="setup-codex only: choose the project's persistent MCP port")
    parser.add_argument("--prompt", help="one-time animation repair prompt token from status")
    parser.add_argument("--choice", choices=("yes", "no"), help="answer-animation-repair only: the user's choice")
    parser.add_argument("--offscreen", action="store_true", help="open a new setup or connect editor with offscreen rendering")
    parser.add_argument("--skill", action="append", default=[], metavar="CLASS_PATH",
                        help="skills only: read instructions for a class path from the live skill catalog; repeatable")
    parser.add_argument("--enable-plugin", action="append", default=[], metavar="NAME",
                        help="enable an installed editor dependency in the project; repeat for multiple plugins")
    args = parser.parse_args()
    repair_actions = ("answer-animation-repair", "decline-animation-repair")
    if bool(args.prompt) != (args.action in repair_actions):
        parser.error("an animation repair answer requires --prompt from the selected project's status")
    if bool(args.choice) != (args.action == "answer-animation-repair"):
        parser.error("answer-animation-repair requires --choice yes or no")
    if args.engine_version and args.action != "create":
        parser.error("--engine-version applies only to create")
    if args.enable_plugin and args.action not in ("create", "enable-plugins"):
        parser.error("--enable-plugin applies only to create or enable-plugins")
    if args.action == "enable-plugins" and not args.enable_plugin:
        parser.error("enable-plugins requires at least one --enable-plugin NAME")
    if args.archive is not None and args.action != "install-sdk":
        parser.error("--archive applies only to install-sdk")
    if args.github is not None and (not args.github or args.action != "install-sdk" or args.archive or args.require_release):
        parser.error("Use --github TAG with install-sdk alone.")
    if args.port is not None and (args.action != "setup-codex" or not 0 < args.port <= 65535):
        parser.error("--port requires setup-codex and a port from 1 to 65535")
    if args.offscreen and args.action not in ("setup-codex", "connect"):
        parser.error("--offscreen applies only to setup-codex or connect")
    if args.skill and args.action != "skills":
        parser.error("--skill applies only to skills")
    if args.require_release and args.action not in ("status", "install-sdk", "setup-codex", "connect", "skills", "call"):
        parser.error("--require-release applies to status, install-sdk, setup-codex, connect, skills, or call")
    if args.action == "list":
        return editors()
    if not args.project or Path(args.project).suffix.lower() != ".uproject":
        raise ValueError("Pass the selected .uproject path.")
    project = Path(args.project).resolve()
    locked = ("connect", "setup-codex", "install-sdk", "create", "enable-plugins", *repair_actions)
    with setup_lock(project) if args.action in locked else nullcontext():
        return run_project(args, project)


def run_project(args, project):
    if args.action == "answer-animation-repair":
        return answer_animation_repair(project, args.prompt, args.choice)
    if args.action == "decline-animation-repair":
        return decline_animation_repair(project, args.prompt)
    if args.action == "create":
        return create(project, args.enable_plugin, args.engine, args.engine_version)
    engine, exe, engine_version = selected_engine(project, args.engine)
    if args.action == "enable-plugins":
        before = project.read_bytes()
        descriptor = json.loads(before.decode("utf-8-sig"))
        changed = enable_references(descriptor, project, engine, args.enable_plugin)
        if changed:
            if chosen(project):
                raise ValueError("Close the selected editor before changing its project plugin references.")
            write_descriptor(project, descriptor, before)
        return {"project": str(project), "changed": changed}
    editor = chosen(project)
    pid = editor["pid"] if editor else None
    installed = sdk(project, engine)
    skill = bool(installed and (installed / "Content/Skills/ConvaiQuickStart.uasset").is_file())
    descriptor = {}
    if installed:
        descriptor = read_plugin(installed / "ConvAI.uplugin")
    sdk_version = descriptor.get("VersionName")
    cloud_avatars = any(m.get("Name") == "ConvaiAvatarStudioEditor" for m in descriptor.get("Modules", []))
    supported_release = SDK_RELEASE if engine_version == PINNED_ENGINE else None
    matches_release = supported_release is not None and sdk_version == supported_release
    sdk_engine = descriptor.get("EngineVersion")
    matches_engine = not sdk_engine or ".".join(sdk_engine.split(".")[:2]) == engine_version
    compatible = skill and matches_engine and (not args.cloud_avatars or cloud_avatars) and (not args.require_release or matches_release)
    native_setup = False
    can_move_port = False
    if installed and args.action in ("status", "sdk-options", "setup-codex", "connect"):
        header = installed / "Source/ConvaiEditor/Public/Services/Mcp/ConvaiMcpSetup.h"
        contract = header.read_bytes() if header.is_file() else b""
        native_setup = b"ApplyRequestedCodexTransport(" in contract
        can_move_port = b"ConvaiSetupMoveFromPort" in contract
    if args.action in ("status", "sdk-options"):
        status = {"project": str(project), "engine": str(engine), "engineVersion": engine_version, "pid": pid, "sdk": str(installed) if installed else None,
                  "sdkVersion": sdk_version, "supportedRelease": supported_release, "compatible": compatible,
                  "quickStartAsset": skill, "cloudAvatars": cloud_avatars, "nativeCodexSetup": native_setup}
        if pid and (progress := editor_progress(project)):
            status["editorProgress"] = progress
        if waiting := pending_editor_decision(pid, project):
            status["waitingForUser"] = waiting
            if token := animation_repair_prompt(project, pid):
                status["animationRepairPrompt"] = token
                base = prompt_directory(project) / f"{pid}-{token}"
                status["animationRepairCliChoices"] = (["yes", "no"] if marker_matches_project(
                    base.with_suffix(".can-accept"), project) else ["no"])
        if args.action == "sdk-options" and not installed:
            status["fab"] = FAB
            try:
                status["github"] = github_package(engine_version)
            except (OSError, ValueError, http.client.HTTPException) as error:
                status["githubError"] = f"Could not verify GitHub availability: {error}"
        return status
    if args.action == "install-sdk":
        if compatible:
            return {"reused": str(installed)}
        if pid:
            raise ValueError("Let the user save and close the selected editor before installing its project SDK.")
        if getattr(args, "github", None):
            if installed:
                raise ValueError("Review the existing Convai installation before changing it.")
            return install(project, engine_version, github=args.github)
        if installed and installed.is_relative_to(project.parent):
            raise ValueError("Review the existing project SDK before upgrading it.")
        return install(project, engine_version, args.archive)
    if args.require_release and supported_release is None:
        raise ValueError(f"No verified public SDK archive is configured for UE {engine_version}.")
    if args.require_release and not matches_release:
        raise ValueError(f"Selected SDK version is {sdk_version or 'unknown or absent'}. "
                         f"Use install-sdk with --require-release to select {SDK_RELEASE}.")
    if not compatible:
        raise ValueError("Install a compatible Convai SDK with the requested capabilities before connecting.")
    if waiting := pending_editor_decision(pid, project):
        raise ValueError(waiting)
    endpoint = codex_endpoint(project)
    setup_request = None
    if args.action == "setup-codex":
        if not native_setup:
            raise ValueError("This SDK exposes persistent setup in Convai Settings > Set Up AI Coding (MCP). "
                             "Select Codex there, then use connect to verify this project.")
        if pid:
            raise ValueError(f"Selected project is already open in editor PID {pid}. Use its Convai Settings > "
                             "Set Up AI Coding (MCP) for persistent setup, or connect to the running project.")
    if args.action == "setup-codex" or (args.action == "connect" and not pid and native_setup and endpoint is None):
        setup_request = uuid.uuid4().hex
    requested_port = getattr(args, "port", None)
    if not pid and requested_port and not port_available(requested_port):
        raise ValueError(f"Requested fixed MCP port {requested_port} is occupied. The project's configuration was preserved.")
    move_from = None
    if not pid and endpoint and args.action in ("setup-codex", "connect") and not port_available(endpoint[0]):
        if requested_port is not None or not can_move_port or automatic_port(project) != endpoint[0]:
            raise ValueError(f"Project MCP port {endpoint[0]} is occupied. Its fixed or externally managed configuration was preserved.")
        move_from = endpoint[0]
        setup_request = uuid.uuid4().hex
    path = endpoint[1] if endpoint else "/mcp"
    launched = None
    if not pid:
        if args.action not in ("connect", "setup-codex"):
            raise ValueError("Selected project is closed. Connect first.")
        if setup_request:
            launch_args = [f"-ConvaiSetupCodexMcp={setup_request}", "-EnablePlugins=" + ",".join((*PLUGINS, "Terminal"))]
            if move_from is not None:
                port = replacement_port(move_from)
                launch_args.extend((f"-ConvaiSetupMoveFromPort={move_from}", f"-ModelContextProtocolPort={port}",
                                    "-ModelContextProtocolStartServer"))
            elif requested_port is not None:
                if endpoint and endpoint[0] != requested_port:
                    raise ValueError("The requested port differs from the existing project Codex configuration.")
                launch_args.extend((f"-ModelContextProtocolPort={requested_port}", "-ConvaiSetupFixedPort"))
            elif endpoint is None:
                launch_args.append(f"-ConvaiSetupAvailablePort={free_port()}")
            else:
                launch_args.append(f"-ModelContextProtocolPort={endpoint[0]}")
        else:
            port = endpoint[0] if endpoint else free_port()
            launch_args = ["-ModelContextProtocolStartServer", f"-ModelContextProtocolPort={port}"]
            if not endpoint:
                launch_args.append("-EnablePlugins=" + ",".join(PLUGINS))
        if getattr(args, "offscreen", False):
            launch_args.append("-RenderOffscreen")
        launched = subprocess.Popen([str(exe), str(project), *launch_args],
                                    cwd=project.parent)
        pid = launched.pid
    deadline = time.monotonic() + (180 if launched else 0)
    if setup_request:
        endpoint = wait_native_setup(project, launched, setup_request, deadline)
        path = endpoint[1]
    timed_out_port = None
    while True:
        if launched and launched.poll() is not None:
            raise ValueError("Editor exited during startup. Inspect the selected project's startup log.")
        if endpoint:
            candidates = [endpoint[0]]
        else:
            candidates = [port] if launched else ports(project)
        if not endpoint and editor and editor.get("launchPort") and editor["launchPort"] not in candidates:
            candidates.append(editor["launchPort"])
        owned = addresses(pid) if candidates else set()
        for candidate in candidates:
            if candidate not in owned:
                continue
            try:
                client = Mcp(candidate, path)
            except TimeoutError:
                if waiting := pending_editor_decision(pid, project):
                    raise ValueError(waiting)
                timed_out_port = candidate
                continue
            except (OSError, ValueError, KeyError, http.client.HTTPException):
                continue
            with closing(client):
                if args.action == "skills":
                    return client.agent_skills(args.skill)
                if args.action == "call":
                    if not args.tool:
                        raise ValueError("Specify a tool from the selected editor's catalog.")
                    params = json.load(sys.stdin) if not sys.stdin.isatty() and args.tool != "list_toolsets" else {}
                    return client.tool(args.tool, params)
                try:
                    instructions = client.agent_skills([SKILL])[SKILL]["instructions"]
                    available_skills = client.agent_skills()
                except (KeyError, ValueError):
                    if not launched:
                        raise
                    continue
                if instructions:
                    return {"project": str(project), "pid": pid, "port": candidate, "path": path,
                            "instructions": instructions, "availableSkills": available_skills}
            if not launched:
                raise ValueError("ConvaiQuickStart is unavailable. Check the project's enabled toolsets and asset discovery.")
        if not can_wait_for_editor(project, deadline, args.action in ("connect", "setup-codex")):
            break
        if waiting := pending_editor_decision(pid, project):
            raise ValueError(waiting)
        time.sleep(2)
    if progress := editor_progress(project):
        raise ValueError(f"Editor PID {pid} is preparing assets. Latest progress at {progress['lastProgressUtc']}. Wait and reconnect to the same project.")
    if timed_out_port is not None:
        raise ValueError(f"Selected editor PID {pid} already owns port {timed_out_port} but timed out during MCP initialization. "
                         "Check the selected editor for a pending dialog or operation, let it finish and retry the same connection.")
    if endpoint:
        raise ValueError(f"Selected editor PID {pid} has no verified MCP listener at the project's configured "
                         f"port {endpoint[0]} and path {path}. Check the selected editor's Model Context Protocol "
                         "port and URL path, then use Convai Settings > Set Up AI Coding (MCP) and reconnect.")
    raise ValueError(f"Selected editor PID {pid} has no verified MCP route. In that editor's Cmd field run "
                     f"ModelContextProtocol.StartServer {free_port()}, then connect again. Check plugin enablement if the command is unavailable.")


if __name__ == "__main__":
    try:
        print(json.dumps(main(), ensure_ascii=True, indent=2))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, http.client.HTTPException, RuntimeError) as error:
        sys.exit(str(error))
