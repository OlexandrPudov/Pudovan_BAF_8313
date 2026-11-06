#!/usr/bin/env python3
# 1c-project-init v1.0 - Initialize or enrich a 1C project from AI workspace
# Python port of init.ps1 (PS1 is the master version).

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.request


# Регистронезависимый ввод — паритет с PS1: в PowerShell имена параметров и [ValidateSet]
# регистр не различают, в argparse совпадение точное.
class CIDict(dict):
    # Ключи храним КАК ЕСТЬ; регистронезависим только поиск.
    def _actual(self, key):
        if not isinstance(key, str) or dict.__contains__(self, key):
            return key
        ci = self.__dict__.get('_ci')
        if ci is None or len(ci) != len(self):
            ci = {k.lower(): k for k in self if isinstance(k, str)}
            self.__dict__['_ci'] = ci
        return ci.get(key.lower(), key)

    def __getitem__(self, key):
        return dict.__getitem__(self, self._actual(key))

    def __contains__(self, key):
        return dict.__contains__(self, self._actual(key))

    def get(self, key, default=None):
        return dict.get(self, self._actual(key), default)

    def pop(self, key, *default):
        return dict.pop(self, self._actual(key), *default)

    def __setitem__(self, key, value):
        dict.__setitem__(self, self._actual(key), value)

def ci_json(obj):
    """Рекурсивно оборачивает разобранный JSON: словари → CIDict, списки обходятся."""
    if isinstance(obj, dict):
        return CIDict((k, ci_json(v)) for k, v in obj.items())
    if isinstance(obj, list):
        return [ci_json(v) for v in obj]
    return obj

def ci_parse_args(parser, argv=None):
    """parse_args по правилам PS: имена параметров и значения choices регистронезависимы."""
    argv = list(sys.argv[1:] if argv is None else argv)
    names = {s.lower(): s for a in parser._actions for s in a.option_strings}
    for i, tok in enumerate(argv):
        if tok.startswith('-') and tok.lower() in names:
            argv[i] = names[tok.lower()]
    # choices — зеркало [ValidateSet]; канонизируем ДО разбора, иначе argparse отвергнет регистр
    choice_map = {}
    for a in parser._actions:
        if a.choices:
            for s in a.option_strings:
                choice_map[s] = {str(c).lower(): c for c in a.choices}
    for i in range(len(argv) - 1):
        m = choice_map.get(argv[i])
        if m and argv[i + 1].lower() in m:
            argv[i + 1] = m[argv[i + 1].lower()]
    return parser.parse_args(argv)


class TerminatingError(Exception):
    """$ErrorActionPreference = 'Stop': the script stops on the first error."""


# ── Helpers ─────────────────────────────────────────────────────────────────

def _is_hidden(path):
    # Get-ChildItem without -Force skips Hidden and System items
    try:
        attrs = os.stat(path, follow_symlinks=False).st_file_attributes
    except (AttributeError, OSError):
        return False
    return bool(attrs & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM))

def list_files_recursive(root):
    """Get-ChildItem -Path root -Recurse -File (order: a directory's files, then its subdirectories)."""
    if not os.path.isdir(root):
        raise TerminatingError("Cannot find path '%s' because it does not exist." % root)
    result = []

    def walk(d):
        try:
            names = sorted(os.listdir(d), key=lambda n: n.lower())
        except OSError:
            return
        subdirs = []
        for n in names:
            full = os.path.join(d, n)
            if _is_hidden(full):
                continue
            if os.path.isdir(full):
                subdirs.append(full)
            else:
                result.append(full)
        for s in subdirs:
            walk(s)

    walk(root)
    return result

def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()

def set_content_utf8(path, text):
    """`$text | Set-Content -Encoding UTF8` (PS 5.1: BOM + text + CRLF)."""
    with open(path, 'wb') as f:
        f.write(b'\xef\xbb\xbf' + text.encode('utf-8') + b'\r\n')

def add_content_utf8(path, text):
    """`Add-Content -Value $text -Encoding UTF8` (BOM only for an empty file, value + CRLF)."""
    empty = not os.path.exists(path) or os.path.getsize(path) == 0
    with open(path, 'ab') as f:
        if empty:
            f.write(b'\xef\xbb\xbf')
        f.write(text.encode('utf-8') + b'\r\n')

def read_text_utf8(path):
    with open(path, 'r', encoding='utf-8-sig', errors='replace') as f:
        return f.read()

def run_native(args):
    """`& exe args 2>$null` under $ErrorActionPreference='Stop' (Windows PowerShell 5.1):
    stdout is returned; any stderr output becomes a terminating error."""
    exe = shutil.which(args[0])
    if not exe:
        raise TerminatingError(
            "The term '%s' is not recognized as the name of a cmdlet, function, script file, or operable "
            "program. Check the spelling of the name, or if a path was included, verify that the path is "
            "correct and try again." % args[0])
    p = subprocess.run([exe] + list(args[1:]), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    err = p.stderr.decode('utf-8', errors='replace').strip()
    if err:
        raise TerminatingError(err.splitlines()[0])
    return [l for l in p.stdout.decode('utf-8', errors='replace').splitlines()]


# ── Main ────────────────────────────────────────────────────────────────────

def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(
        description='Initialize or enrich a 1C project from AI workspace', allow_abbrev=False)
    parser.add_argument('-TargetPath', dest='TargetPath', required=True)
    parser.add_argument('-Mode', dest='Mode', choices=['new', 'enrich', 'auto'], default='auto')
    args = ci_parse_args(parser)

    try:
        run(args)
    except TerminatingError as e:
        sys.stdout.flush()
        print('%s : %s' % (os.path.abspath(__file__), e), file=sys.stderr)
        sys.exit(1)


def run(args):
    target_path = args.TargetPath
    mode = args.Mode
    # scripts/ -> 1c-project-init/ -> skills/ -> .claude/ -> workspace root
    workspace_path = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..'))

    skills_src = os.path.join(workspace_path, '.claude', 'skills')
    docs_src = os.path.join(workspace_path, '.claude', 'docs')
    skills_dst = os.path.join(target_path, '.claude', 'skills')
    docs_dst = os.path.join(target_path, '.claude', 'docs')

    # Auto-detect mode
    if mode == 'auto':
        mode = 'enrich' if os.path.exists(skills_dst) else 'new'

    print('Mode: %s' % mode)
    print('Source: %s' % workspace_path)
    print('Target: %s' % target_path)
    print('')

    created = []
    updated = []
    skipped = []

    def copy_if_newer(src, dst, label):
        if not os.path.exists(dst):
            shutil.copy2(src, dst)
            created.append(label)
        else:
            if md5(src) != md5(dst):
                shutil.copy2(src, dst)
                updated.append(label)
            else:
                skipped.append(label)

    # ── Skills ──────────────────────────────────────────────────────────────
    print('Syncing skills...')
    os.makedirs(skills_dst, exist_ok=True)

    for full in list_files_recursive(skills_src):
        rel = full[len(skills_src) + 1:]
        # Skip the init skill itself to avoid self-copy issues
        if rel.lower().startswith('1c-project-init'):
            continue
        dst = os.path.join(skills_dst, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        copy_if_newer(full, dst, 'skills/' + rel)

    # ── Docs (always overwrite - platform specs are source-of-truth) ────────
    print('Syncing docs...')
    os.makedirs(docs_dst, exist_ok=True)

    for full in list_files_recursive(docs_src):
        rel = full[len(docs_src) + 1:]
        dst = os.path.join(docs_dst, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(full, dst)
        updated.append('docs/' + rel)

    # ── New project scaffold ────────────────────────────────────────────────
    if mode == 'new':
        print('Creating project scaffold...')

        dirs = [
            'src',
            'openspec\\changes',
            'openspec\\specs',
            'openspec\\archive',
            'docs',
            'presentations',
            'playwright-screenshots',
        ]
        for d in dirs:
            path = os.path.join(target_path, d)
            if not os.path.exists(path):
                os.makedirs(path, exist_ok=True)
                created.append('dir: %s' % d)

        # playwright-screenshots/.gitkeep
        gitkeep = os.path.join(target_path, 'playwright-screenshots', '.gitkeep')
        if not os.path.exists(gitkeep):
            os.makedirs(os.path.dirname(gitkeep), exist_ok=True)
            open(gitkeep, 'wb').close()
            created.append('playwright-screenshots/.gitkeep')

        # .gitignore - add playwright screenshots entries
        gitignore_path = os.path.join(target_path, '.gitignore')
        if os.path.exists(gitignore_path):
            content = read_text_utf8(gitignore_path)
            if 'playwright-screenshots' not in content.lower():
                add_content_utf8(gitignore_path,
                                 '\n# Playwright screenshots (auto-generated)\nplaywright-screenshots/*.png\n'
                                 'playwright-screenshots/*.jpg\nplaywright-screenshots/*.jpeg\n')
                updated.append('.gitignore (playwright-screenshots)')
        else:
            set_content_utf8(gitignore_path,
                             '# Playwright screenshots (auto-generated)\nplaywright-screenshots/*.png\n'
                             'playwright-screenshots/*.jpg\nplaywright-screenshots/*.jpeg\n')
            created.append('.gitignore')

        # openspec/project.md placeholder
        project_md = os.path.join(target_path, 'openspec', 'project.md')
        if not os.path.exists(project_md):
            set_content_utf8(project_md, '# Project Context\n\n<!-- AI: fill this with project goals, conventions, architecture -->\n')
            created.append('openspec/project.md')

    # ── 1c-creds.json (central credentials file, created once per machine) ──
    print('Checking 1c-creds.json...')
    creds_file = os.path.join(os.environ.get('USERPROFILE', ''), '.claude', '1c-creds.json')
    if not os.path.exists(creds_file):
        os.makedirs(os.path.dirname(creds_file), exist_ok=True)
        set_content_utf8(creds_file, '\n'.join([
            '{',
            '  "_note": "Credentials for mcp-1c-bridge.py. Keyed by base URL (without /hs/ai). Not committed anywhere.",',
            '  "http://YOUR_EDT_SERVER/KAF": {"user": "r.safiulin", "password": "FILL_ME"},',
            '  "default":                  {"user": "r.safiulin", "password": "FILL_ME"}',
            '}',
        ]))
        created.append('~/.claude/1c-creds.json (FILL IN PASSWORDS)')
        print('  + Created ~/.claude/1c-creds.json - fill in passwords!')
    else:
        print('  ~/.claude/1c-creds.json already exists')

    # ── .claude/settings.json ───────────────────────────────────────────────
    settings_path = os.path.join(target_path, '.claude', 'settings.json')
    if not os.path.exists(settings_path):
        os.makedirs(os.path.dirname(settings_path), exist_ok=True)
        set_content_utf8(settings_path, '\n'.join([
            '{',
            '  "permissions": {',
            '    "allow": [',
            '      "Bash(git *)",',
            '      "Bash(powershell *)",',
            '      "mcp__rlm-toolkit__*"',
            '    ]',
            '  }',
            '}',
        ]))
        created.append('.claude/settings.json')

    # ── Gitea remote setup ──────────────────────────────────────────────────
    gitea_url = 'http://YOUR_SERVER:3000'
    gitea_token = os.environ.get('GITEA_TOKEN')
    if not gitea_token:
        cred_md = os.path.join(os.environ.get('USERPROFILE', ''), '.claude', 'private', 'credentials.md')
        if not os.path.exists(cred_md):
            raise TerminatingError("Cannot find path '%s' because it does not exist." % cred_md)
        m = re.search(r'GITEA_TOKEN:\s*`([^`]+)`', read_text_utf8(cred_md), re.IGNORECASE)
        if not m:
            raise TerminatingError('Cannot index into a null array.')
        gitea_token = m.group(1)
    project_name = os.path.basename(target_path.rstrip('\\/'))

    print('Setting up Gitea remote...')

    if os.path.exists(os.path.join(target_path, '.git')):
        remotes = run_native(['git', '-C', target_path, 'remote'])
        if 'gitea' not in [r.lower() for r in remotes]:
            # Create repo in Gitea if not exists
            body = json.dumps({'name': project_name, 'private': True, 'auto_init': False}).encode('utf-8')
            try:
                req = urllib.request.Request(gitea_url + '/api/v1/user/repos', data=body, method='POST',
                                             headers={'Authorization': 'token ' + gitea_token,
                                                      'Content-Type': 'application/json'})
                urllib.request.urlopen(req, timeout=100).read()
            except Exception:
                pass

            remote_url = 'http://admin:admin123@YOUR_SERVER:3000/admin/%s.git' % project_name
            run_native(['git', '-C', target_path, 'remote', 'add', 'gitea', remote_url])
            created.append('git remote: gitea')
            print('  + Added gitea remote: %s' % remote_url)
        else:
            print('  gitea remote already exists')
    else:
        print('  Not a git repo, skipping gitea remote')

    # ── bsl-lsp-bridge ──────────────────────────────────────────────────────
    print('Checking bsl-lsp-bridge...')
    container_name = 'mcp-lsp-%s' % project_name
    container_running = run_native(['ssh', 'root@YOUR_SERVER', 'docker ps -q --filter name=%s' % container_name])
    if not any(l for l in container_running):
        run_native(['ssh', 'root@YOUR_SERVER', 'bash /opt/start-bsl-lsp.sh %s %s/src' % (project_name, project_name)])
        created.append('bsl-lsp-bridge: %s' % container_name)
        print('  + Started container: %s' % container_name)
    else:
        print('  %s already running' % container_name)

    # ── Extension: Load XML -> DB + Build CFE ───────────────────────────────
    v8_project_file = os.path.join(target_path, '.v8-project.json')
    if os.path.exists(v8_project_file):
        try:
            v8_proj = ci_json(json.loads(read_text_utf8(v8_project_file)))

            v8_bin = v8_proj.get('v8path')
            if not v8_bin:
                import glob
                exes = sorted(glob.glob(r'C:\Program Files\1cv8\*\bin\1cv8.exe'), key=lambda p: p.lower(), reverse=True)
                v8_bin = os.path.dirname(exes[0]) if exes else None

            if v8_bin:
                v8_exe = os.path.join(v8_bin, '1cv8.exe')
                dbs = v8_proj.get('databases') or []
                if not isinstance(dbs, list):
                    dbs = [dbs]

                for db in dbs:
                    if not isinstance(db, dict) or not db.get('extensionName') or not db.get('configSrc'):
                        continue

                    ext_name = db['extensionName']
                    config_src = db['configSrc']
                    dist_dir = os.path.join(target_path, 'dist')
                    cfe_file = os.path.join(dist_dir, '%s.cfe' % ext_name)

                    # Connection args
                    if db.get('server'):
                        conn_args = '/S"%s/%s"' % (db.get('server'), db.get('ref') or '')
                    elif db.get('path'):
                        conn_args = '/F"%s"' % db.get('path')
                    else:
                        conn_args = None
                    if not conn_args:
                        continue

                    auth_args = ''
                    if db.get('user'):
                        auth_args += ' /N"%s"' % db.get('user')
                    if db.get('password'):
                        auth_args += ' /P"%s"' % db.get('password')

                    fd, log_file = tempfile.mkstemp(suffix='.tmp')
                    os.close(fd)

                    print('  Loading XML -> %s @ %s...' % (ext_name, db.get('ref') or ''))
                    load_args = ('DESIGNER %s%s /LoadConfigFromFiles "%s" -Format Hierarchical -Extension "%s" '
                                 '/UpdateDBCfg /Out "%s" /DisableStartupDialogs'
                                 % (conn_args, auth_args, config_src, ext_name, log_file))
                    p = subprocess.run('"%s" %s' % (v8_exe, load_args))
                    if p.returncode == 0:
                        created.append('extension loaded: %s' % ext_name)
                        print('  OK Loaded and applied')

                        os.makedirs(dist_dir, exist_ok=True)
                        print('  Building CFE -> dist/%s.cfe...' % ext_name)
                        dump_args = ('DESIGNER %s%s /DumpCfg "%s" -Extension "%s" /Out "%s" /DisableStartupDialogs'
                                     % (conn_args, auth_args, cfe_file, ext_name, log_file))
                        p2 = subprocess.run('"%s" %s' % (v8_exe, dump_args))
                        if p2.returncode == 0:
                            created.append('dist/%s.cfe' % ext_name)
                            print('  OK CFE saved: dist/%s.cfe' % ext_name)
                        else:
                            print('  FAIL CFE dump failed (exit %d)' % p2.returncode)
                            if os.path.exists(log_file):
                                for line in read_text_utf8(log_file).splitlines()[-5:]:
                                    print(line)
                    else:
                        print('  FAIL Load failed (exit %d)' % p.returncode)
                        if os.path.exists(log_file):
                            for line in read_text_utf8(log_file).splitlines()[-5:]:
                                print(line)
                    try:
                        os.remove(log_file)
                    except OSError:
                        pass
            else:
                print('  1cv8.exe not found, skipping extension deploy')
        except Exception as e:
            print('  Warning: .v8-project.json processing failed: %s' % e)

    # ── Summary ─────────────────────────────────────────────────────────────
    print('')
    print('=== DONE ===')
    print('Mode: %s | Target: %s' % (mode, target_path))
    print('')

    if created:
        print('Created (%d):' % len(created))
        for item in created[:20]:
            print('  + %s' % item)
        if len(created) > 20:
            print('  ... and %d more' % (len(created) - 20))
    if updated:
        print('Updated (%d):' % len(updated))
        for item in [u for u in updated if not u.lower().startswith('docs/')][:10]:
            print('  ~ %s' % item)
        docs_count = len([u for u in updated if u.lower().startswith('docs/')])
        if docs_count > 0:
            print('  ~ docs: %d files refreshed' % docs_count)
    if skipped:
        print('Unchanged: %d skills' % len(skipped))

    print('')
    print('Next steps for AI: generate CLAUDE.md, .mcp.json, .v8-project.json')


if __name__ == '__main__':
    main()
