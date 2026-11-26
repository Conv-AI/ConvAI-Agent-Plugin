#!/usr/bin/env python3
"""Copy shared/skills into every platform package.

  python3 scripts/build.py          # sync skills from shared/skills
  python3 scripts/build.py --check  # fail if a package's skills drifted
  python3 scripts/build.py --zip    # write dist/<platform>-<version>.zip
  python3 scripts/build.py \\
      --mcp-url https://mcp-api-preview.convai.com/mcp \\
      --out dist/preview
      # test build pointing at another MCP endpoint
"""
import argparse
import filecmp
import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHARED = ROOT / "shared" / "skills"
PACKAGES = {
    "openai": ROOT / "packages" / "openai",
    "claude": ROOT / "packages" / "claude",
    "grok-bot": ROOT / "packages" / "grok-bot",
}
MCP_FILES = {"openai": "mcp.json", "claude": ".mcp.json", "grok-bot": "mcp.json"}


def drifted(a: Path, b: Path) -> bool:
    if not b.is_dir():
        return True
    cmp = filecmp.dircmp(a, b, ignore=[*filecmp.DEFAULT_IGNORES, "__pycache__"])
    if cmp.left_only or cmp.right_only or cmp.diff_files or cmp.funny_files:
        return True
    return any(drifted(a / d, b / d) for d in cmp.common_dirs)


def sync(dest: Path) -> None:
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(SHARED, dest, ignore=shutil.ignore_patterns("__pycache__"))


def version() -> str:
    plugin = PACKAGES["openai"] / "plugin.json"
    return json.loads(plugin.read_text(encoding="utf-8"))["version"]


def zip_dir(src: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(src.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                zf.write(path, path.relative_to(src))
    print(f"wrote {target.relative_to(ROOT)}")


def build_local_codex() -> None:
    """Desktop preview uses the existing registered authoring connection."""
    source = PACKAGES["openai"]
    dest = ROOT / "dist" / "local-openai"
    manifest = json.loads((source / "plugin.json").read_text(encoding="utf-8"))
    for name in ("assets", "skills"):
        sync_target = dest / name
        if sync_target.exists():
            shutil.rmtree(sync_target)
        shutil.copytree(source / name, sync_target, ignore=shutil.ignore_patterns("__pycache__"))
    overlay = dest / ".codex-plugin"
    overlay.mkdir(exist_ok=True)
    preview = {
        "name": manifest["name"], "version": manifest["version"],
        "description": manifest["description"], "skills": "./skills/",
        "interface": manifest["extensions"]["com.openai"]["interface"],
        "apps": "./.app.json",
    }
    (overlay / "plugin.json").write_text(json.dumps(preview, indent=2) + "\n")
    apps = {"apps": {"convai": {"id": "asdk_app_6ac4cf6467048191a51888a2600180da", "required": False}}}
    (dest / ".app.json").write_text(json.dumps(apps, indent=2) + "\n")
    print("built local Codex preview with the registered Convai authoring connection")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--zip", action="store_true")
    parser.add_argument("--local-codex", action="store_true", help="build the local desktop marketplace preview")
    parser.add_argument("--mcp-url")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    if args.check:
        bad = [
            name
            for name, pkg in PACKAGES.items()
            if drifted(SHARED, pkg / "skills")
        ]
        if bad:
            print(
                "skills drifted from shared/skills in: "
                f"{', '.join(bad)}; run scripts/build.py",
                file=sys.stderr,
            )
            return 1
        print("skills in sync")
        return 0

    for pkg in PACKAGES.values():
        sync(pkg / "skills")
    print(f"synced skills into {', '.join(f'packages/{name}' for name in PACKAGES)}")

    if args.local_codex:
        build_local_codex()

    if args.mcp_url:
        out = (args.out or ROOT / "dist" / "custom").resolve()
        for name, pkg in PACKAGES.items():
            target = out / name
            shutil.rmtree(target, ignore_errors=True)
            shutil.copytree(pkg, target)
            mcp_path = target / MCP_FILES[name]
            mcp = json.loads(mcp_path.read_text(encoding="utf-8"))
            for server in mcp["mcpServers"].values():
                server["url"] = args.mcp_url
            mcp_path.write_text(json.dumps(mcp, indent=2) + "\n")
        print(f"wrote test packages for {args.mcp_url} to {out}")

    if args.zip:
        for name, pkg in PACKAGES.items():
            archive = f"convai-agent-authoring-{name}-{version()}.zip"
            zip_dir(pkg, ROOT / "dist" / archive)
    return 0


if __name__ == "__main__":
    sys.exit(main())
