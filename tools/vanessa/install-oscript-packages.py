# -*- coding: utf-8 -*-
"""Install OneScript packages (vanessa-runner, add, ...) from GitHub sources, without hub.oscript.io.

hub.oscript.io is closed by the corporate proxy, github.com (git over https) is open.
For each package: find its GitHub repo, clone the tag of the required version, read packagedef,
recurse into dependencies, copy the package into <oscript>\\lib\\<name> and make bin\\<exe>.bat.

Usage (from P:\\o.pudov\\1С8313):
    python -I tools\\vanessa\\install-oscript-packages.py vanessa-runner add
    python -I tools\\vanessa\\install-oscript-packages.py --dry-run vanessa-runner
Options:
    --oscript DIR   OneScript root (default tools\\oscript-2.2.1)
    --cache DIR     where to clone (default %TEMP%\\oscript-pkg-cache)
    --dry-run       resolve and print the plan only
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_DIR = os.path.dirname(HERE)
GIT = os.path.join(TOOLS_DIR, "git", "MinGit-2.56.0.4", "cmd", "git.exe")

OWNERS = ["oscript-library", "autumn-library", "vanessa-opensource", "nixel2007", "artbear",
          "khorevaa", "arkuznetsov", "EvilBeaver", "Stepa86", "silverbulleters", "pumbaEO",
          "bia-technologies", "1c-syntax", "Segate-ekb", "otymko", "sfaqer", "ret-Phoenix"]
# package name -> "owner/repo" when the repo name differs or the search is ambiguous
KNOWN = {
    "add": "vanessa-opensource/add",
    "vanessa-runner": "vanessa-opensource/vanessa-runner",
    "coveragebsl": "yukon39/CoverageBSL",
    "1connector": "vbondarevsky/1connector",
}
SKIP_DIRS = {".git", ".github", ".vscode", "tests", "test", "spec", "features", "docs", "doc",
             "examples", "example", "oscript_modules", "build", "coverage", ".bsl-language-server"}
EXCLUDE_EXT = {".ospx"}


def vtuple(v):
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums[:4]) if nums else ()


def http_status(url):
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "oscript-pkg-installer"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return 0


def git(*args, cwd=None):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    return subprocess.run([GIT, *args], cwd=cwd, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def find_repos(name, cache):
    """All existing candidate repos (oscript-library often holds stale mirrors, so keep every hit)."""
    if name in KNOWN:
        return [KNOWN[name]]
    if name in cache:
        return cache[name]
    hits = [f"{o}/{name}" for o in OWNERS if http_status(f"https://github.com/{o}/{name}") == 200]
    if hits:
        cache[name] = hits
        return hits
    r = find_repo_search(name)
    cache[name] = [r] if r else []
    return cache[name]


def find_repo_search(name):
    # last resort: GitHub search API (10 req/min unauthenticated)
    q = urllib.parse.quote(f"{name} in:name packagedef")
    try:
        req = urllib.request.Request(f"https://api.github.com/search/repositories?q={urllib.parse.quote(name)}+in:name&per_page=10",
                                     headers={"User-Agent": "oscript-pkg-installer"})
        with urllib.request.urlopen(req, timeout=30) as r:
            items = json.load(r).get("items", [])
        for it in items:
            if it["name"].lower() == name.lower():
                return it["full_name"]
    except Exception as e:
        print(f"  ! search failed for {name}: {e}")
    return None


def list_tags(repo):
    r = git("ls-remote", "--tags", f"https://github.com/{repo}")
    tags = {}
    for line in r.stdout.splitlines():
        ref = line.split("\t")[-1]
        if ref.endswith("^{}"):
            continue
        tag = ref.replace("refs/tags/", "")
        t = vtuple(tag)
        if t and not re.search(r"(rc|alpha|beta|pre)", tag, re.I):
            tags.setdefault(t, tag)
    return tags


def pick_tag(tags, minver):
    if not tags:
        return None
    if not minver:
        return tags[max(tags)]
    want = vtuple(minver)
    want3 = (want + (0, 0, 0))[:3]
    for t in sorted(tags):
        if (t + (0, 0, 0))[:3] == want3:
            return tags[t]
    ge = [t for t in sorted(tags) if t >= want]
    return tags[ge[0]] if ge else None


def parse_packagedef(path):
    text = open(path, encoding="utf-8-sig", errors="replace").read()
    text_nc = re.sub(r"//[^\n]*", "", text)
    d = {
        "name": (re.search(r'\.Имя\(\s*"([^"]+)"', text_nc) or [None, None])[1],
        "version": (re.search(r'\.Версия\(\s*"([^"]+)"', text_nc) or [None, None])[1],
        "engine": (re.search(r'\.ВерсияСреды\(\s*"([^"]+)"', text_nc) or [None, None])[1],
        "deps": re.findall(r'\.ЗависитОт\(\s*"([^"]+)"\s*(?:,\s*"([^"]*)")?', text_nc),
        "include": re.findall(r'\.ВключитьФайл\(\s*"([^"]+)"', text_nc),
        "exe": re.findall(r'\.ИсполняемыйФайл\(\s*"([^"]+)"\s*(?:,\s*"([^"]*)")?', text_nc),
    }
    return d


def clone(repo, tag, cache_dir):
    dest = os.path.join(cache_dir, repo.replace("/", "__") + "@" + tag)
    if os.path.isdir(os.path.join(dest, ".git")):
        return dest
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    branch = [] if tag == "HEAD" else ["--branch", tag]
    r = git("-c", "advice.detachedHead=false", "-c", "core.longpaths=true", "clone",
            "-c", "core.longpaths=true", "--depth", "1", *branch,
            f"https://github.com/{repo}", dest)
    if r.returncode != 0:
        raise RuntimeError(f"git clone {repo}@{tag}: {r.stderr.strip()}")
    return dest


def installed_version(lib_dir, name):
    pd = os.path.join(lib_dir, name, "packagedef")
    if os.path.isfile(pd):
        return parse_packagedef(pd)["version"]
    return None


def write_lib_config(pkg_dir):
    """Like opm: build lib.config from .ОпределяетКласс/.ОпределяетМодуль of packagedef (if no lib.config)."""
    cfg = os.path.join(pkg_dir, "lib.config")
    pdp = os.path.join(pkg_dir, "packagedef")
    if os.path.exists(cfg) or not os.path.isfile(pdp):
        return False
    text = re.sub(r"//[^\n]*", "", open(pdp, encoding="utf-8-sig", errors="replace").read())
    decl = re.findall(r'\.Определяет(Класс|Модуль)\(\s*"([^"]+)"\s*,\s*"([^"]+)"', text)
    if not decl:
        return False
    from xml.sax.saxutils import quoteattr
    lines = ['<?xml version="1.0" encoding="utf-8"?>',
             '<package-def xmlns="http://oscript.io/schemas/lib-config/1.0">']
    for kind, ident, path in decl:
        tag = "class" if kind == "Класс" else "module"
        lines.append(f'    <{tag} name={quoteattr(ident)} file={quoteattr(path.replace(chr(92), "/"))}/>')
    lines.append("</package-def>")
    with open(cfg, "w", encoding="utf-8", newline="\r\n") as f:
        f.write("\n".join(lines) + "\n")
    return True


def copy_package(src, dst, include):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.makedirs(dst)
    items = include or [n for n in os.listdir(src)]
    for item in items:
        item = item.strip("/\\")
        if item in SKIP_DIRS or item.startswith("."):
            continue
        s = os.path.join(src, item)
        d = os.path.join(dst, item)
        if os.path.isdir(s):
            shutil.copytree(s, d, ignore=shutil.ignore_patterns(".git", *(n for n in SKIP_DIRS if n not in ("build",))))
        elif os.path.isfile(s) and os.path.splitext(s)[1] not in EXCLUDE_EXT:
            shutil.copy2(s, d)
    pd = os.path.join(src, "packagedef")
    if os.path.isfile(pd) and not os.path.exists(os.path.join(dst, "packagedef")):
        shutil.copy2(pd, dst)
    write_lib_config(dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("packages", nargs="*")
    ap.add_argument("--fix-libconfig", action="store_true",
                    help="only generate missing lib.config for packages already in lib")
    ap.add_argument("--oscript", default=os.path.join(TOOLS_DIR, "oscript-2.2.1"))
    ap.add_argument("--cache", default=os.path.join(tempfile.gettempdir(), "oscript-pkg-cache"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    lib_dir = os.path.join(a.oscript, "lib")
    bin_dir = os.path.join(a.oscript, "bin")
    if a.fix_libconfig:
        for n in sorted(os.listdir(lib_dir)):
            if os.path.isdir(os.path.join(lib_dir, n)) and write_lib_config(os.path.join(lib_dir, n)):
                print(f"lib.config: {n}")
        return 0
    if not a.packages:
        ap.error("packages required")
    engine = "2.2.1"
    m = re.search(r"oscript-([\d.]+)", a.oscript)
    if m:
        engine = m.group(1)
    os.makedirs(a.cache, exist_ok=True)

    repo_cache = {}
    need = {}          # name -> max required min version ('' = any)
    resolved = {}      # name -> dict(repo, tag, dir, pd)
    queue = [(p.split("@")[0], p.split("@")[1] if "@" in p else "") for p in a.packages]
    problems = []

    top = [p.split("@")[0] for p in a.packages]
    while queue:
        name, ver = queue.pop(0)
        prev = need.get(name)
        if prev is not None and vtuple(ver) <= vtuple(prev):
            continue
        need[name] = ver
        if name in resolved and vtuple(resolved[name]["pd"]["version"] or resolved[name]["tag"]) >= vtuple(ver):
            continue
        have = installed_version(lib_dir, name)
        if have and vtuple(have) >= vtuple(ver) and name not in top:
            print(f"= {name} {have} already installed (needs >= {ver or 'any'})")
            continue
        repos = find_repos(name, repo_cache)
        if not repos:
            problems.append(f"{name}: repo not found")
            print(f"! {name}: repo not found")
            continue
        repo = tag = None
        best = None
        for rp in repos:
            tags = list_tags(rp)
            t = pick_tag(tags, ver)
            if t:
                repo, tag = rp, t
                break
            if tags and (best is None or max(tags) > best[0]):
                best = (max(tags), rp)
        if not tag:
            # no matching tag: take the default branch of the most up-to-date repo, check packagedef version
            rp = best[1] if best else repos[0]
            repo, tag = rp, "HEAD"
        try:
            d = clone(repo, tag, a.cache)
        except RuntimeError as e:
            problems.append(str(e))
            print(f"! {e}")
            continue
        pdp = os.path.join(d, "packagedef")
        pd = parse_packagedef(pdp) if os.path.isfile(pdp) else {"name": name, "version": tag, "engine": None,
                                                                   "deps": [], "include": [], "exe": []}
        if tag == "HEAD":
            if ver and vtuple(pd["version"]) < vtuple(ver):
                problems.append(f"{name}: needs >= {ver}, best found {repo} {pd['version']}")
                print(f"! {name}: needs >= {ver}, best found {repo} {pd['version']}")
                continue
            tag = "HEAD(" + (pd["version"] or "?") + ")"
        if pd["engine"] and vtuple(pd["engine"]) > vtuple(engine):
            problems.append(f"{name} {tag}: needs OneScript {pd['engine']}")
        if pd["name"] and pd["name"] != name:
            print(f"  ~ {repo}: packagedef name is {pd['name']}")
        resolved[name] = {"repo": repo, "tag": tag, "dir": d, "pd": pd}
        print(f"+ {name} {tag}  ({repo})  deps: {', '.join(n + (' ' + v if v else '') for n, v in pd['deps']) or '-'}")
        for dn, dv in pd["deps"]:
            queue.append((dn, dv))

    print()
    print(f"Plan: {len(resolved)} packages to install into {lib_dir}")
    if problems:
        print("Problems:")
        for p in problems:
            print("  - " + p)
    if a.dry_run:
        return 1 if problems else 0

    for name, r in resolved.items():
        dst = os.path.join(lib_dir, name)
        copy_package(r["dir"], dst, r["pd"]["include"])
        for path, exe in r["pd"]["exe"]:
            exe = exe or os.path.splitext(os.path.basename(path))[0]
            rel = path.replace("/", "\\")
            with open(os.path.join(bin_dir, exe + ".bat"), "w", encoding="ascii", newline="\r\n") as f:
                f.write(f'@oscript "%~dp0..\\lib\\{name}\\{rel}" %*\n')
            print(f"  bin\\{exe}.bat -> lib\\{name}\\{rel}")
        print(f"installed {name} {r['tag']}")
    with open(os.path.join(lib_dir, "installed-from-github.json"), "w", encoding="utf-8") as f:
        json.dump({n: {"repo": r["repo"], "tag": r["tag"]} for n, r in resolved.items()}, f,
                  ensure_ascii=False, indent=2)
    return 1 if problems else 0


if __name__ == "__main__":
    import urllib.parse  # noqa: E402  (used in find_repo)
    sys.exit(main())
