---
name: form-validate
description: Валидация управляемой формы 1С. Используй после создания или модификации формы для проверки корректности
argument-hint: <FormPath> [-Detailed] [-MaxErrors 30]
allowed-tools:
  - Bash
  - PowerShell
  - Read
  - Glob
---

> **Лише керовані форми** (`Ext/Form.xml`). Звичайні форми (`Ext/Form.bin`, `<FormType>Ordinary</FormType>`) ця навичка не обробляє. Платформа 8.3.13, режим 8.2.13: результат завантажити в копію бази перед використанням (`1c-compat-8213` §3–4).

# /form-validate — валидация управляемой формы 1С

## Параметры

| Параметр  | Обяз. | Умолч. | Описание                                |
|-----------|:-----:|---------|-----------------------------------------|
| FormPath  | да    | —       | Путь к файлу Form.xml                   |
| Detailed  | нет   | —       | Подробный вывод (все проверки, включая успешные) |
| MaxErrors | нет   | 30      | Остановиться после N ошибок              |

## Команда

```powershell
python ".claude/skills/form-validate/scripts/form-validate.py" -FormPath "Catalogs/Номенклатура/Forms/ФормаЭлемента"
python ".claude/skills/form-validate/scripts/form-validate.py" -FormPath "src/МояОбработка/Forms/Форма/Ext/Form.xml"
```

