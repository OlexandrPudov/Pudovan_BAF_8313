# Стан навичок: що працює, а що ні (перевірка 31.10.2026)

Аудит 176 навичок з чотирьох джерел (83 `cc-1c-skills` + 55 `1c-ai-development-kit`
+ 24 `ai_rules_1c` + 14 власних). Через перекриття id у devkit 32 навички
затінені `cc-1c-skills` → **фактично доступні 144 унікальних id**.

## 1. Середовище (перевірено командами, не з документів)

| Що | Стан |
|---|---|
| 1С 8.3.19.1150, x86: `1cv8`, `1cv8c`, `ibcmd` | ✅ |
| `V83.COMConnector` (x86-реєстрація) | ✅ (запит `Справочник.Валюты` = 4 рядки) |
| Windows PowerShell 5.1 + `pwsh` 7.6.9 | ✅ |
| Node 24.22 / npm 11.19 / Playwright + Chromium | ✅ |
| Python 3.13 **x64**, `v8unpack` CLI | ✅ |
| **Pillow у Python** | ✅ Pillow 13.0.0 (`img-grid`, `img-grid-analysis` працюють) |
| OneScript 2.2.0 `C:\Tools\oscript-2.2.0\bin`, `vrunner.bat` | ✅ (не в `PATH`) |
| Vanessa-Automation single-EPF, ADD 6.9.5 | ✅ |
| `git` 2.56 и `gh` 2.103 | ✅ на диске, ❌ **не в `PATH` процесса агента** |
| Java / EDT / 1С:Напарник | ❌ |
| Apache2.4 (служба) + публикация `demobas` на `:8081` | ✅ (запущена) |
| Проксі MCP-toolkit `:6003` | ✅ (працює, `/mcp` віддає 12 інструментів) |
| Сесія 1С для toolkit | ✅ (1cv8c + `MCP_Toolkit.epf`, `channel=default`) |
| MCP-серверы в `.opencode/opencode.json` | `bsl-ls`, `1c-bridge`, `1c-mcp-toolkit`, `vrunner` |
| Базы `DemoBAS`, `DemoBASHRM`, `Conversion21`, `Conversion30` | ✅ |
| Індекси `.cache/{demobas,hrms}-index.json` | ✅ |

## 2. Працюють — перевірено запуском у цьому сеансі

| Навичка | Чим підтверджено |
|---|---|
| `cf-info` | DemoBAS: формат 2.12, підтримка вендора, сумісність 8.3.12 |
| `meta-info` | `Справочник.Валюты` → 8 реквізитів |
| `db-query` | 32-бітний рантайм, `КОЛИЧЕСТВО(*)` = 4 |
| `web-info` | корінь проєкту, Apache, публикація `demobas` |
| `1c-client-test` | тонкий клієнт, 9 дій, `Status: passed`, 20,6 с |
| `1c-config-index` / `1c-query-validate` / `1c-bsl-validate` | індекси на місці, скрипти на місці |
| `1c-localization` | 0 помилок, 0 «на перевірку» |

## 3. Працюють — передумови є, у цьому сеансі не запускалися

**`cc-1c-skills` (82 з 83)** — усе, що працює по XML-вигрузці та через CLI:
`cf-*`, `cfe-*`, `epf-*`, `erf-*`, `form-*`, `mxl-*`, `skd-*`, `meta-*`, `role-*`,
`subsystem-*`, `interface-*`, `xdto-*`, `template-*`, `help-add`, `support-edit`,
`epf-bsp-*`, `form-patterns`, `epf-*`/`erf-*`, `v8-xsd-fetch` (потрібен інтернет),
`db-create`, `db-dump-*`, `db-load-*`, `db-update`, `db-run`, `db-cfe-admin`,
`web-publish`, `web-stop`, `web-unpublish`, `web-test` (Node+Playwright+публікація).

**Власні (10 з 14)**: `1c-bsp-api`, `1c-ssl-patterns`, `1c-modules`,
`1c-mxl-layout`, `epf-help-template`, `zup-hr-api-reference`,
`1c-config-index`, `1c-query-validate`, `1c-bsl-validate`, `1c-localization`.
Решта (`kd2-rules`, `kd31-rules`, `1c-mcp-toolkit`, `cleverence-mslx`) — §5.

**`ai_rules_1c` (9)**: `caveman`, `handoff`, `md-to-docx`, `mermaid-diagrams`,
`powershell-windows`, `prompt-enhancer`, `v8unpack-cf`, `1c-change-package`,
`1c-ui-regression` (як настанова).

**devkit (20 унікальних)**: обгортки `epf-expert`, `erf-expert`, `mxl-expert`,
`role-expert`, `subsystem-expert`, `inspect`, `validate` (кличуть скрипти
`cc-1c-skills`), процесні `brainstorm`, `openspec-apply/archive/proposal`,
`write-plan`, `subagent-dev`, `session-save/restore/retro`, `playwright-test`,
`1c-project-init`, довідкові `bsp-patterns`, `1c-query-opt`.

## 4. Працюють з оговоркою

| Навичка | Оговорка |
|---|---|
| `db-load-git` | `git` є, але **не в `PATH` процесу агента** → запускати з нового терміналу або повним шляхом `C:\Program Files\Git\cmd\git.exe` |
| `db-repo` | потрібне підключене сховище конфігурації; зараз жодного немає |
| `db-query`, `1c-client-test`, `db-run` | 32-бітний рантайм: `SysWOW64\WindowsPowerShell\v1.0\powershell.exe` (COM) або явний `-V8Path` (немає `1cv8c.exe` у `tools\v8shim`) |
| `web-publish` | Apache працює службою; запис у `C:\Tools\apache24` і перезапуск служби — **потрібні права адміністратора** → виконує користувач |
| `support-edit` | база DemoBAS read-only; навичка знімає замок — це усвідомлена зміна стану підтримки |
| `erf-build`, `erf-dump`, `erf-validate` | у SKILL.md посилання на `scripts/epf-*.ps1`, яких у каталозі немає; функціонал робить `epf-*` |
| `img-grid`, `img-grid-analysis` | ✅ працюють (Pillow 13.0.0 встановлено) |

## 5. Не працюють — чого не вистачає

| Навичка (або група) | Причина | Що треба |
|---|---|---|
| `kd2-rules`, `kd31-rules` | проксі MCP-toolkit не піднято (`:6003`, `:6011` закриті) | `tools\mcp-toolkit\start-proxy.ps1` + сесія 1С з `MCP_Toolkit.epf` (див. `AGENTS.md`); `kd31` — ще й канал `conv30` |
| `1c-code-search`, `1c-impact`, `1c-meta-info`, `1c-form-inspect`, `1c-metadata-manage`, `1c-live-ib`, `1c-platform-help`, `1c-qa-testing`, `1c-validate`, `1c-business-tests`, `1c-templates-memory`, `mcp-1c-tools` | потрібні вендорні MCP-сервери `code-metadata`, `graph`, `docs`, `SSL`, `1c-qa`, `1c-data-mcp`, memory — їх немає на диску (окремі сервіси/образи) | підключити ці сервіси; замість них працюють `bsl-ls`, `1c-bridge`, `1c-mcp-toolkit`, `vrunner` |
| `1c-repository-manage` | немає підключеного сховища (`.dev.env` → `REPOSITORY_PATH`) | підключити базу до сховища конфігурації |
| `1c-help-mcp`, `1c-test-runner`, `1c-web-session` (devkit) | те саме: docs MCP, `1c-ai-debug`, Playwright MCP | підключити відповідні MCP або використати `1c-query-validate` / `1c-client-test` / `web-test` |
| `transcribe` | потрібен ключ Gemini API | змінна середовища з ключем |
| `cleverence-mslx` | немає жодного реального `.mslx` на диску (інспектор і самотест працюють) | отримати файли конфігурації Mobile SMARTS |

## 6. Виправлено в цьому сеансі

0. **Підключено три MCP-сервери** (крім наявного `bsl-ls`): `1c-bridge`
   (наш міст), `1c-mcp-toolkit` (remote `:6003/mcp`, 12 інструментів) і
   `vrunner` (vanessa-runner, 61 інструмент). Одночасно встановлено **Pillow
   13.0.0** — `img-grid` і `img-grid-analysis` працюють. Локалізовано
   `MCP_Toolkit.epf` (ru+uk) — див. `tools\mcp-toolkit-uk\README.md`.

1. **Junction-и для devkit** (23 нові) + `.claude\skills` → `.opencode\skills`.
   До цього devkit-SKILL.md посилалися на `.claude/skills/<id>/scripts/...`
   (118 згадок), і ці шляхи не існували. Тепер `epf-expert`, `1c-project-init`
   та інші знаходять свої скрипти.
2. **83 junction-и для `cc-1c-skills`** створені раніше — шляхи `.opencode/skills/<id>/...`
   з документації працюють.

## 7. Як перевірити самому

```powershell
# BSL-аналіз (єдиний підключений MCP)
#   у сеансі агента: bsl-ls analyze_file

# запит до живих даних
C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe -NoProfile `
  -File ".opencode\skills\db-query\scripts\db-query.ps1" `
  -InfoBasePath "D:\DB83\DemoBAS" -UserName "<користувач>" `
  -QueryText "ВЫБРАТЬ КОЛИЧЕСТВО(*) КАК Всего ИЗ Справочник.Валюты"

# UI тонкого клієнта
pwsh -NoProfile -File ".opencode\skills\1c-client-test\scripts\client-test.ps1" `
  -ScenarioPath "tmp\client-scenario.json" -ValidateScenarioOnly

# веб-публікація
powershell -NoProfile -File ".opencode\skills\web-info\scripts\web-info.ps1"
```
