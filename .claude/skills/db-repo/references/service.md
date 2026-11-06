# Сервисные операции

## set-label — метка на версию

```powershell
python ".claude/skills/db-repo/scripts/db-repo.py" -Command set-label -InfoBasePath "P:\o.pudov\Acc_copy" -Label "Релиз 1.2" -Version 120 -Comment "Передано в тест"
```

Без `-Version` метка ставится на последнюю версию. Несуществующая версия — ошибка.

## optimize — оптимизация хранения

```powershell
python ".claude/skills/db-repo/scripts/db-repo.py" -Command optimize -InfoBasePath "P:\o.pudov\Acc_copy"
```

Оптимизирует хранение данных в хранилище. Операция долгая.

## clear-cache — очистка кеша

```powershell
python ".claude/skills/db-repo/scripts/db-repo.py" -Command clear-cache -InfoBasePath "P:\o.pudov\Acc_copy" -CacheScope local
```

| `-CacheScope` | Что чистит |
|---------------|------------|
| `local` (по умолчанию) | Локальный кеш версий конфигурации |
| `global` | Глобальный кеш версий |
| `db` | Локальную базу данных хранилища |

Пригождается, когда хранилище ведёт себя странно после сбоя сети или отката версии.
