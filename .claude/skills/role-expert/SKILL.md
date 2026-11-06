---
name: role-expert
description: >
  Этот навык (Skills) MUST быть вызван когда нужно создать новую роль 1С с набором прав на объекты.
  SHOULD также вызывать при настройке разграничения доступа для новой функциональности.
  Do NOT использовать для анализа роли — используй inspect; для валидации — validate;
  для изменения существующей роли — meta-edit.
argument-hint: "<JsonPath> <RolesDir>"
allowed-tools:
  - Bash
  - PowerShell
  - Read
  - Write
  - Glob
---

# /role-expert — Создание роли 1С из JSON DSL

Принимает JSON-определение роли → генерирует `Roles/Имя.xml` (метаданные) и `Roles/Имя/Ext/Rights.xml` (права). UUID автоматически.

## Usage

```
/role-expert <JsonPath> <RolesDir>
```

| Параметр | Описание |
|----------|----------|
| `JsonPath` | Путь к JSON-определению роли |
| `RolesDir` | Каталог `Roles/` в исходниках конфигурации |

## Команда

```powershell
python ".claude/skills/role-compile/scripts/role-compile.py" -JsonPath "<json>" -OutputDir "<RolesDir>"
```

`<Role>ИмяРоли</Role>` автоматически добавляется в `<ChildObjects>` файла `Configuration.xml` (ожидается в parent от `RolesDir`).

## DSL-формат

Описание JSON DSL для определения роли: `.claude/skills/role-expert/dsl-reference.md`

## Смежные операции

| Задача | Навык |
|--------|-------|
| Анализ прав роли | `/inspect` (режим role-info) |
| Валидация роли | `/validate` (режим role) |
| Изменение свойств объекта | `/meta-edit` |
