# MCPToolkit — украинская локализация (ru + uk)

Локализованная сборка внешней обработки `MCP_Toolkit.epf` из
[ROCTUP/1c-mcp-toolkit](https://github.com/ROCTUP/1c-mcp-toolkit) (v1.9.0).
Правило проекта — `1c-localization`: каждый подпись двумя языками, каждое
сообщение через `НСтр`.

## Что лежит

| Файл / каталог | Что это |
|---|---|
| `src\MCPToolkit.xml` + `src\MCPToolkit\` | XML-исходники обработки в формате **2.12** (родной для платформы 8.3.19), уже локализованные |
| `MCP_Toolkit.epf` | собранная обработка (1,8 МБ) — она же лежит в `.claude\skills\1c-mcp-toolkit\bin\MCP_Toolkit.epf`; оригинал рядом как `MCP_Toolkit.epf.orig` |

## Что локализовано

| Объект | Объём |
|---|---|
| XML формы (`Forms\*\Ext\Form.xml`, `Templates\*.xml`) | **184 блока** `<Title>`, `<Synonym>`, `<ToolTip>`, `<Presentation>`, `<EditFormat>` получили второй `<v8:item>` с `uk`; английские/машинные значения (имена инструментов `execute_query`, версия, URL, аббревиатуры `ACC`/`IBAN`/`ORG`, «●», «Тип», «Статус», `ЧГ=`) продублированы как есть |
| модули форм (`Forms\*\Ext\Form\Module.bsl`) | 46 сообщений обёрнуты в `НСтр("ru='…';uk='…'")` — `ВызватьИсключение`, `ПоказатьПредупреждение`, заголовки надписей и кнопок; плюс тексты, которые собираются в коде: **корневые узлы дерева** («Константи», «Довідники», «Документи», «Регістри бухгалтерії» …), фрагменты сводки «(N явних правил)», «, агресивний режим» и отображаемые имена источника набора («Налаштування за замовчуванням», «Збережені налаштування», «Імпорт із файлу») |

**Ключ и подпись разделены.** «Настройки по умолчанию» / «Сохраненные настройки» /
«Импорт из файла» остаются **машинными ключами** (по ним строится дерево и
сравнивается источник), а показывается через `НСтр` в
`ОбновитьИсточникНабораНаСервере` — иначе localization ломает логику.

**Что остаётся русским осознанно:** имена объектов метаданных в листьях дерева
(«Валюты», «Контрагенты» …) — это данные конфигурации (синонимы BAS), а не наши
подписи; и имена колонок-реквизитов (`Объект`, `Тип`) там, где платформа берёт их
из имени реквизита.

Проверено:

- `check-localization.ps1 -Path tools\mcp-toolkit-uk\src` → **0 ошибок**, 0 предупреждений («все заголовки окон и все НСтр содержат ru и uk»);
- 18 XML-файлов well-formed;
- BSL Language Server: ошибок столько же, сколько в оригинальном дампе (725/54 — чужой lint), `MultilingualString*` = 0, `Typo` = эталон после `sync-typo-dictionary.ps1 -Apply`.

## Почему исходники в формате 2.12, а не как в upstream

Апстрим держит исходники в формате **2.20** (платформа 8.3.24+). Наша 8.3.19 их
не читает: `/LoadExternalDataProcessorOrReportFromFiles` отвечает «Невідома версія
формату 2.20». Поэтому схема такая:

1. `/DumpExternalDataProcessorOrReportToFiles` из рабочего `MCP_Toolkit.epf` —
   платформа 8.3.19 выгружает свой формат 2.12;
2. локализация этого дерева (скрипты см. ниже);
3. сборка обратно `/LoadExternalDataProcessorOrReportFromFiles`.

Так же собиралось расширение `CodexTestBridge` (см. `tools\codex-test-bridge\LOCAL-NOTES.md`).

## Пересборка

Сначала — **проверка компиляции** (штатный `/CheckConfig` на временной базе-стубе;
`/LoadExternalDataProcessorOrReportFromFiles` модули не компилирует, поэтому без
этого шага синтаксическая ошибка доезжает до открытия формы):

```powershell
powershell -NoProfile -File ".claude\skills\epf-build\scripts\epf-build.ps1" `
  -InfoBasePath "$PWD\tmp\mcptoolkit-ib" `
  -SourceFile "$PWD\tools\mcp-toolkit-uk\src\MCPToolkit.xml" `
  -OutputFile "$PWD\tmp\check.epf" -Checks modules
# код 0 — модули компилируются; 1 — в выводе файл:строка и текст ошибки платформы
```

Работает на 8.3.19 только после патча 5 в
`.opencode\vendor\cc-1c-skills-port-opencode\LOCAL-PATCHES.md`
(в стуб-базу добавлен формат 2.12 → `Version8_3_12`).

Затем — сборка:

```powershell
$v8 = 'C:\Program Files\1cv8\8.3.19.1150\bin\1cv8.exe'
$ib = '<любая файловая база, например tmp\mcptoolkit-ib>'

& $v8 DESIGNER "/F$ib" /LoadExternalDataProcessorOrReportFromFiles `
  "$PWD\tools\mcp-toolkit-uk\src\MCPToolkit.xml" `
  "$PWD\tools\mcp-toolkit-uk\MCP_Toolkit.epf" /DisableStartupDialogs
```

Затем скопировать `MCP_Toolkit.epf` в `.claude\skills\1c-mcp-toolkit\bin\`
(оригинал сохраняется как `MCP_Toolkit.epf.orig`).

### Грабли (проверено на практике)

- В формате 2.12 у тегов есть атрибуты: `<Title formatted="false">`,
  `<ExtendedTooltip …><Title formatted="false">`. Регулярка без `(?=[\s>])`
  и без учёта атрибутов их пропускает — остаются блоки без `uk`.
- Есть **самозакрывающиеся** `<Presentation/>`; шаблон `<Presentation…>.*?</Presentation>`
  без запрета на `/` захватывает их и ломает XML («start tag does not match end tag»).
  Правильный вид: `<(?P<tag>Title|Synonym|ToolTip|Presentation|EditFormat)(?=[\s>])(?P<attrs>[^>]*)>`.
- `<EditFormat>` и `<Presentation>` тоже проверяет `check-localization.ps1`, поэтому
  их нужно локализовать (или дублировать машинное значение).
- Корневой `MCPToolkit.xml` лежит **рядом** с каталогом `MCPToolkit\`, а не внутри —
  его `<Synonym>` в обход «каталога исходников» не попадает.
- **Вставка `НСтр` внутри вызова добавляет скобку.** Если литерал был последним
  аргументом (`…, "Константы"));`), после обёртки нужно **три** закрывающие скобки
  (`…, НСтр("ru='…';uk='…'")));`): одна закрывает `НСтр`, вторая — конструктор,
  третья — внешний вызов. Нехватка одной даёт ошибку платформы «Очікується символ ')'»
  уже при открытии формы. Ловится гейтом `/CheckConfig` (см. выше), а не сборкой EPF.

## Перезапуск сеанса с локализованной обработкой

Обработка должна работать с тем же `channel`, на который смотрит MCP-клиент,
иначе вызовы падают по таймауту `channel 'default'`:

```powershell
& 'C:\Program Files\1cv8\8.3.19.1150\bin\1cv8c.exe' /F"D:\DB83\DemoBAS" `
  "/N<пользователь>" `
  "/Execute$PWD\.claude\skills\1c-mcp-toolkit\bin\MCP_Toolkit.epf" `
  '/C"startup;mode=proxy;url=http://localhost:6003;channel=default"' /DisableStartupDialogs
```

Проверка UI (без установки расширения): `1c-client-test -AttachProcessId <pid>` со
сценарием, который ищет украинские подписи («Підключення», «Режим підключення»,
«Підключитися»). Проверено: 8 действий, `Status: passed`, артефакты в
`tmp\ui-mcptoolkit\`.

## Скрипты локализации (в `tmp\`, одноразовые)

`mcp-step1.py` (инвентаризация), `mcp-localize.py` (правка), `mcp-normalize-xml.py`
(форматирование блоков), `mcp-verify.py` (контроль). Работают по переменной
`MCP_SRC` — каталог с `Forms/`, `Templates/`, `Ext/`.

## Ограничение

Скриншот из самой обработки (`get_screenshot`) не работает: нативная компонента
`ScreenCapture` не зарегистрирована (нужны права администратора —
`regsvr32`, правило `AGENTS.md`). Снимки делать через `1c-client-test`.
