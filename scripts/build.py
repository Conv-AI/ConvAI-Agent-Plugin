#!/usr/bin/env python3
"""Copy shared/skills into the platform packages.

Every skill goes to every platform unless shared/skill-targets.json lists the
platforms it is for.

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
TARGETS = ROOT / "shared" / "skill-targets.json"
PACKAGES = {
    "openai": ROOT / "packages" / "openai",
    "claude": ROOT / "packages" / "claude",
    "grok-bot": ROOT / "packages" / "grok-bot",
    "antigravity": ROOT / "packages" / "antigravity",
}
MCP_FILES = {
    "openai": "mcp.json",
    "claude": ".mcp.json",
    "grok-bot": "mcp.json",
    "antigravity": "mcp_config.json",
}


def drifted(a: Path, b: Path) -> bool:
    if not b.is_dir():
        return True
    cmp = filecmp.dircmp(a, b)
    if cmp.left_only or cmp.right_only or cmp.diff_files or cmp.funny_files:
        return True
    return any(drifted(a / d, b / d) for d in cmp.common_dirs)


def skills_by_platform() -> dict[str, set[str]]:
    """Return the skill names each platform package ships."""
    skills = {path.name for path in SHARED.iterdir() if path.is_dir()}
    targets = json.loads(TARGETS.read_text())
    for skill, platforms in targets.items():
        if skill not in skills:
            raise ValueError(f"{TARGETS.name}: {skill!r} is not a skill in shared/skills")
        if not isinstance(platforms, list) or not platforms:
            raise ValueError(f"{TARGETS.name}: {skill!r} must list at least one platform")
        unknown = [name for name in platforms if name not in PACKAGES]
        if unknown:
            raise ValueError(f"{TARGETS.name}: {skill!r} has unknown platforms {unknown}")
    return {
        platform: {
            skill for skill in skills if platform in targets.get(skill, PACKAGES)
        }
        for platform in PACKAGES
    }


def package_drifted(dest: Path, skills: set[str]) -> bool:
    if not dest.is_dir() or {path.name for path in dest.iterdir()} != skills:
        return True
    return any(drifted(SHARED / skill, dest / skill) for skill in skills)


def sync(dest: Path, skills: set[str]) -> None:
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    for skill in sorted(skills):
        shutil.copytree(SHARED / skill, dest / skill)


def version() -> str:
    plugin = PACKAGES["openai"] / "plugin.json"
    return json.loads(plugin.read_text())["version"]


def zip_dir(src: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(src.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(src))
    print(f"wrote {target.relative_to(ROOT)}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--zip", action="store_true")
    parser.add_argument("--mcp-url")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    try:
        shipped = skills_by_platform()
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    if args.check:
        bad = [
            name
            for name, pkg in PACKAGES.items()
            if package_drifted(pkg / "skills", shipped[name])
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

    for name, pkg in PACKAGES.items():
        sync(pkg / "skills", shipped[name])
    print(f"synced skills into {', '.join(f'packages/{name}' for name in PACKAGES)}")

    if args.mcp_url:
        out = (args.out or ROOT / "dist" / "custom").resolve()
        for name, pkg in PACKAGES.items():
            target = out / name
            shutil.rmtree(target, ignore_errors=True)
            shutil.copytree(pkg, target)
            mcp_path = target / MCP_FILES[name]
            mcp = json.loads(mcp_path.read_text())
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
