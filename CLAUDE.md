@AGENTS.md

## Claude Code

- Навички (Skills) лежать у `.claude\skills\` — це єдине джерело і для Claude Code, і для OpenCode
  (`.opencode\opencode.json` → `"skills": [".claude/skills"]`). Копій в інших місцях не робити.
- **Скрипти `.ps1` тут не запускаються**: групова політика `UserPolicy = AllSigned`, а
  `-ExecutionPolicy Bypass` її не перекриває. Обходити політику не можна. Тому:
  - запускати `.py`-варіант скрипта навички: `python .claude/skills/<навичка>/scripts/<скрипт>.py …`
    (параметри ті самі, що в `.ps1`, у вигляді `-Param значення`);
  - утиліти `tools\` теж мають `.py` (`setup-8313.py`, `rebuild-index.py`, `preview-xlsx.py`,
    `vanessa\run-*.py` тощо);
  - якщо трапиться скрипт лише з `.ps1`, сказати про це користувачу й не шукати обхідних шляхів
    (можна перенести на Python, як інші, за `docs\python-porting-guide.md`).
- **Усі програми встановлюються лише в `P:\o.pudov\1С8313\tools\`** (не в `C:\Tools`,
  не в `Program Files`, не в профіль): `tools\git\`, `tools\add\`, `tools\oscript-2.2.1\`,
  `tools\vanessa-automation\`, `tools\bsl-language-server\`. Дистрибутиви — у `distr\`.
- Git — MinGit у `tools\git\MinGit-2.56.0.4\cmd` (у PATH користувача; у вже відкритій консолі
  може бути потрібно `$env:Path += ";P:\o.pudov\1С8313\tools\git\MinGit-2.56.0.4\cmd"`). Проєкт — Git-репозиторій;
  `src\` (вигрузки баз), `distr\`, `backup\` не версіонуються.
- Довідка платформи 8.3.13 (Синтакс-Помічник): `python tools\platform-api-83\platform83.py check|show|scan …`.
