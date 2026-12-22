#!/usr/bin/env python3
"""Generate the Friday plugin packages for the Chinese agent platforms.

The skills are not edited here. They come from PreSeen/cosens-plugin, at the commit pinned in
source/skills.lock, and are rebranded to Friday. Edit source/brand.json for the brand, URLs and
Chinese text. This script writes:
  plugins/workbuddy/friday/   WorkBuddy plugin (Claude plugin layout, skills only)
  plugins/workbuddy/connector/ WorkBuddy Connector market package (connector-meta.json, mcp.json)
  plugins/doubao/friday/      Doubao plugin (plugin.json with com.doubao, mcp.json, skills)
  plugins/qwenwork/friday/    Qwen Work: connector/ plus skills/ (separate uploads)
  .codebuddy-plugin/marketplace.json
                              marketplace so WorkBuddy can add this repository
and, with --zip, the upload archives in dist/.

--check regenerates in memory and fails if a committed file differs.
--update-skills moves the pin in source/skills.lock to the current cosens-plugin main.
--skills-dir DIR uses a local checkout of cosens-plugin's source/ instead of the pin (offline work).
"""
from __future__ import annotations

import argparse
import io
import re
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "source"
UPSTREAM = "PreSeen/cosens-plugin"
BRAND_WORDS = (("CoSens", "Friday"), ("Cosens", "Friday"), ("cosens", "friday"))
GENERATED = ("plugins", ".codebuddy-plugin")
DOUBAO_SKILL_NAMES = {
    "recall": "Friday 召回",
    "remember": "Friday 记忆",
    "document": "Friday 文档上传",
    "workflow": "Friday Recipe",
}

# Doubao shows display_description in its Chinese store, so it gets Chinese text.
DOUBAO_SKILL_DESCRIPTIONS = {
    "recall": "开始较大的工作前，从 Friday 召回项目、个人偏好和既往决定等长期上下文。",
    "remember": "把确认要长期保留的偏好、决定、约定和工作总结保存到 Friday。",
    "document": "把用户授权的长文件和文档上传到 Friday，成为可检索的记忆。",
    "workflow": "做任务前先复用 Friday 中已有的 Recipe，完成后把可复用的方法学成 Recipe。",
}

PROMPTS = {
    "recall": "Recall prior decisions for this project.",
    "remember": "Remember the durable conclusion from this task.",
    "document": "Upload this file so it becomes searchable memory.",
    "workflow": "Find a Recipe for this kind of work.",
}


def dump(data: object) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def brand() -> dict:
    return json.loads((SOURCE / "brand.json").read_text(encoding="utf-8"))


def pinned_sha() -> str:
    return (SOURCE / "skills.lock").read_text(encoding="utf-8").strip()


def fetch_upstream(sha: str, dest: Path) -> Path:
    """Download the cosens-plugin tarball for sha and return its source/ directory."""
    url = f"https://codeload.github.com/{UPSTREAM}/tar.gz/{sha}"
    with urllib.request.urlopen(url, timeout=60) as response:
        data = response.read()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        archive.extractall(dest, filter="data")
    (top,) = [p for p in dest.iterdir() if p.is_dir()]
    return top / "source"


def upstream_main_sha() -> str:
    out = subprocess.run(
        ["git", "ls-remote", f"https://github.com/{UPSTREAM}.git", "refs/heads/main"],
        check=True, capture_output=True, text=True,
    ).stdout
    return out.split()[0]


def rebrand(text: str) -> str:
    for old, new in BRAND_WORDS:
        text = text.replace(old, new)
    return text


SKILL_PREFIX = "friday-"


def prefixed(text: str, names) -> str:
    """Point the skill names in front matter and in backticked cross-references at the prefixed names."""
    for name in names:
        text = re.sub(rf"^name: {name}$", f"name: {SKILL_PREFIX}{name}", text, flags=re.M)
        text = text.replace(f"`{name}` skill", f"`{SKILL_PREFIX}{name}` skill")
        text = text.replace(f"the {name} skill", f"the `{SKILL_PREFIX}{name}` skill")
    return text


def write_skills(upstream: Path, dest: Path, extra_front_matter=None, prefix=False) -> None:
    """Copy the upstream skills with the Friday brand. Qwen Work also wants display_name,
    author, version and initial_prompt in the front matter, and Doubao wants a metadata block;
    extra_front_matter(name, description) returns the lines to add.

    prefix=True names each skill friday-<name>: Doubao and Qwen Work install skills one by one,
    outside a plugin namespace, so bare names such as recall would collide with other plugins."""
    skills = sorted((upstream / "skills").iterdir())
    names = [skill.name for skill in skills]
    for skill in skills:
        target = dest / ((SKILL_PREFIX if prefix else "") + skill.name)
        shutil.copytree(skill, target, ignore=shutil.ignore_patterns("__pycache__"))
        for path in target.rglob("*"):
            if path.is_file() and path.suffix in (".md", ".txt", ".json"):
                text = rebrand(path.read_text(encoding="utf-8"))
                path.write_text(prefixed(text, names) if prefix else text, encoding="utf-8")
        if extra_front_matter:
            skill_md = target / "SKILL.md"
            _, front, body = skill_md.read_text(encoding="utf-8").split("---\n", 2)
            description = re.search(r"^description: (.*)$", front, re.M).group(1)
            skill_md.write_text("---\n" + front + extra_front_matter(skill.name, description) + "---\n" + body, encoding="utf-8")


def write_workbuddy(dest: Path, upstream: Path, m: dict, b: dict) -> None:
    """WorkBuddy reads the Claude plugin layout. No hooks: their format is not verified there."""
    write_skills(upstream, dest / "skills")
    (dest / ".claude-plugin").mkdir(parents=True)
    manifest = {
        "name": b["name"],
        "displayName": b["displayName"],
        "version": m["version"],
        "description": b["description"],
        "author": b["author"],
        "homepage": b["homepage"],
        "keywords": m["keywords"],
        "license": m["license"],
        "privacyPolicyUrl": b["privacyPolicyUrl"],
        "termsOfServiceUrl": b["termsOfServiceUrl"],
    }
    (dest / ".claude-plugin" / "plugin.json").write_text(dump(manifest), encoding="utf-8")
    mcp = {"mcpServers": {b["displayName"]: {"type": "http", "url": b["mcpUrl"]}}}
    (dest / ".mcp.json").write_text(dump(mcp), encoding="utf-8")
    shutil.copyfile(ROOT / "LICENSE", dest / "LICENSE")


def write_workbuddy_connector(dest: Path, upstream: Path, m: dict, b: dict) -> None:
    """WorkBuddy's Connector market takes connector-meta.json + mcp.json + icon + skills/.
    OAuth runs in WorkBuddy's cloud (auth_mode server-side, dynamic client registration)."""
    dest.mkdir(parents=True)
    meta = {
        "name": b["displayName"],
        "name_zh": b["displayNameZh"],
        "name_en": b["displayName"],
        "description": b["descriptionZh"],
        "description_zh": b["descriptionZh"],
        "description_en": b["description"],
        "source": b["name"],
        "type": "mcp",
        "auth_mode": "server-side",
        "version": m["version"],
        "examples_zh": b["examplesZh"],
        "examples_en": b["examplesEn"],
        "minWorkbuddyVersion": "4.24.0",
        "server_auth": {
            "auth_type": "mcp_oauth",
            "data": {"mcp_oauth": {"server_url": b["mcpUrl"], "scopes": b["oauthScopes"]}},
        },
    }
    (dest / "connector-meta.json").write_text(dump(meta), encoding="utf-8")
    mcp = {"mcpServers": {b["name"]: {"type": "streamableHttp", "url": b["mcpUrl"], "timeout": 30000}}}
    (dest / "mcp.json").write_text(dump(mcp), encoding="utf-8")
    shutil.copyfile(SOURCE / "logo.png", dest / "icon.png")
    write_skills(upstream, dest / "skills", prefix=True)


def write_doubao(dest: Path, upstream: Path, m: dict, b: dict) -> None:
    """Doubao package: plugin.json with the com.doubao extension, mcp.json, skills, icon."""
    def metadata(name: str, _description: str) -> str:
        return (
            "metadata:\n"
            f"  display_name: {json.dumps(DOUBAO_SKILL_NAMES[name], ensure_ascii=False)}\n"
            f"  display_description: {json.dumps(DOUBAO_SKILL_DESCRIPTIONS[name], ensure_ascii=False)}\n"
        )

    write_skills(upstream, dest / "skills", metadata, prefix=True)
    icon = dest / "com.doubao" / "assets"
    icon.mkdir(parents=True)
    shutil.copyfile(SOURCE / "logo.png", icon / "plugin-icon.png")
    shown = {
        "displayName": {"zh": b["displayNameZh"], "en": b["displayName"]},
        "displayDescription": {"zh": b["descriptionZh"], "en": b["description"]},
    }
    manifest = {
        "name": b["name"],
        "version": m["version"],
        "description": b["descriptionZh"],
        "author": b["author"],
        "homepage": b["homepage"],
        "license": m["license"],
        "extensions": {
            "com.doubao": {
                "displayName": shown["displayName"],
                "description": {"zh": b["descriptionZh"], "en": b["description"]},
                "icon": "./com.doubao/assets/plugin-icon.png",
                "mcpServers": {b["displayName"]: shown},
            }
        },
    }
    (dest / "plugin.json").write_text(dump(manifest), encoding="utf-8")
    mcp = {"mcpServers": {b["displayName"]: {"type": "streamable-http", "url": b["mcpUrl"]}}}
    (dest / "mcp.json").write_text(dump(mcp), encoding="utf-8")
    shutil.copyfile(ROOT / "LICENSE", dest / "LICENSE")


def write_qwenwork(dest: Path, upstream: Path, m: dict, b: dict) -> None:
    """Qwen Work takes two uploads: the MCP connector zip and the skills zips."""
    connector = dest / "connector"
    connector.mkdir(parents=True)
    info = {
        "server_key": b["name"],  # Qwen Work: 2-128 lowercase letters, digits, _ or -
        "display_name": b["displayName"],
        "display_name_cn": b["displayNameZh"],
        "description": b["descriptionZh"],
        "version": m["version"],
        "provider_name": b["author"]["name"],
        "category_code": b["qwenworkCategory"],
        "tags": ["memory", "recipe"],
    }
    (connector / "connector.json").write_text(dump(info), encoding="utf-8")
    mcp = {"mcpServers": {b["name"]: {"type": "http", "url": b["mcpUrl"], "auth_type": "oauth"}}}
    (connector / ".mcp.json").write_text(dump(mcp), encoding="utf-8")
    (connector / "assets").mkdir()
    shutil.copyfile(SOURCE / "logo.png", connector / "assets" / "icon.png")

    def front(name: str, _description: str) -> str:
        return (
            f"display_name: {b['displayName']} {name}\n"
            f"author: {b['author']['name']}\n"
            f"version: {m['version']}\n"
            f"initial_prompt: {PROMPTS[name]}\n"
        )

    write_skills(upstream, dest / "skills", front, prefix=True)


def generate(out: Path, upstream: Path) -> None:
    m = json.loads((upstream / "plugin.json").read_text(encoding="utf-8"))
    b = brand()
    write_workbuddy(out / "plugins" / "workbuddy" / b["name"], upstream, m, b)
    write_workbuddy_connector(out / "plugins" / "workbuddy" / "connector", upstream, m, b)
    write_doubao(out / "plugins" / "doubao" / b["name"], upstream, m, b)
    write_qwenwork(out / "plugins" / "qwenwork" / b["name"], upstream, m, b)
    catalog = {
        "name": "friday-plugin",
        "description": "Friday plugins for WorkBuddy and CodeBuddy.",
        "owner": b["author"],
        "plugins": [
            {
                "name": b["name"],
                "source": f"./plugins/workbuddy/{b['name']}",
                "description": b["description"],
                "version": m["version"],
                "category": b["category"],
                "homepage": b["homepage"],
                "author": b["author"],
            }
        ],
    }
    (out / ".codebuddy-plugin").mkdir(parents=True)
    (out / ".codebuddy-plugin" / "marketplace.json").write_text(dump(catalog), encoding="utf-8")


def files(base: Path) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    for top in GENERATED:
        for path in sorted((base / top).rglob("*")) if (base / top).exists() else []:
            if path.is_file() and "__pycache__" not in path.parts:
                found[path.relative_to(base).as_posix()] = path.read_bytes()
    return found


def build_zip(name: str, version: str, plugin: Path, label: str) -> Path:
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    target = dist / f"{name}-{label}-{version}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(plugin.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, path.relative_to(plugin).as_posix())
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="fail if committed generated files are stale")
    parser.add_argument("--zip", action="store_true", help="also write the upload archives to dist/")
    parser.add_argument("--update-skills", action="store_true", help="pin source/skills.lock to cosens-plugin main")
    parser.add_argument("--skills-dir", type=Path, help="use this cosens-plugin source/ directory instead of the pin")
    args = parser.parse_args()
    if args.update_skills:
        sha = upstream_main_sha()
        (SOURCE / "skills.lock").write_text(sha + "\n", encoding="utf-8")
        print(f"Pinned {UPSTREAM} {sha}")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        upstream = args.skills_dir or fetch_upstream(pinned_sha(), tmp_path / "upstream")
        generate(tmp_path / "out", upstream)
        out = tmp_path / "out"
        expected = files(out)
        if args.check:
            actual = files(ROOT)
            stale = sorted(k for k in expected.keys() | actual.keys() if expected.get(k) != actual.get(k))
            if stale:
                print("Generated files are stale; run scripts/build.py:", *stale, sep="\n  ", file=sys.stderr)
                return 1
            print(f"OK: {len(expected)} generated files match the pinned skills")
            return 0
        for top in GENERATED:
            shutil.rmtree(ROOT / top, ignore_errors=True)
            if (out / top).exists():
                shutil.copytree(out / top, ROOT / top)
        print(f"Wrote {len(expected)} files")
        if args.zip:
            m = json.loads((upstream / "plugin.json").read_text(encoding="utf-8"))
            b = brand()
            for label in ("workbuddy", "doubao"):
                path = build_zip(b["name"], m["version"], ROOT / "plugins" / label / b["name"], label)
                print(f"Wrote {path.relative_to(ROOT)}")
            print(f"Wrote {build_zip(b['name'], m['version'], ROOT / 'plugins' / 'workbuddy' / 'connector', 'workbuddy-connector').relative_to(ROOT)}")
            qwen = ROOT / "plugins" / "qwenwork" / b["name"]
            for label, plugin in (("qwenwork-connector", qwen / "connector"),
                                  *((f"qwenwork-skill-{d.name}", d) for d in sorted((qwen / "skills").iterdir()))):
                print(f"Wrote {build_zip(b['name'], m['version'], plugin, label).relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
