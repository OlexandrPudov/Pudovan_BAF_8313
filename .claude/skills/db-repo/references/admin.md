# Администрирование хранилища

## create — создать хранилище

```powershell
python ".claude/skills/db-repo/scripts/db-repo.py" -Command create -InfoBasePath "P:\o.pudov\Acc_copy" -RepositoryPath "C:\Repo\MyApp" -RepositoryUser "Admin" -RepositoryPassword "…"
```

| Параметр | Описание |
|----------|----------|
| `-NoBind` | Не подключать базу к созданному хранилищу |
| `-AllowConfigurationChanges` | Включить возможность изменения, если конфигурация на поддержке без неё |
| `-ChangesAllowedRule <правило>` | Правило для объектов, изменения которых разрешены поставщиком |
| `-ChangesNotRecommendedRule <правило>` | То же для «изменения не рекомендуются» |

Правила: `ObjectNotEditable`, `ObjectIsEditableSupportEnabled`, `ObjectNotSupported`.

Без `-NoBind` база сразу подключается к созданному хранилищу. Создание — это версия 1.

Для расширения: `-Extension "<Имя>"` и отдельный путь — у расширения своё хранилище.

## add-user — создать пользователя

```powershell
python ".claude/skills/db-repo/scripts/db-repo.py" -Command add-user -InfoBasePath "P:\o.pudov\Acc_copy" -NewUser "Ivanov" -NewUserPassword "…" -Rights LockObjects
```

| Право | Что даёт |
|-------|----------|
| `ReadOnly` | Просмотр |
| `LockObjects` | Захват объектов |
| `ManageConfigurationVersions` | Изменение состава версий |
| `Administration` | Административные функции |

`-RestoreDeletedUser` — восстановить одноимённого удалённого. Если пользователь с таким именем
существует, он **не** будет добавлен. Выполняющий должен иметь административные права.

## copy-users — скопировать пользователей из другого хранилища

```powershell
python ".claude/skills/db-repo/scripts/db-repo.py" -Command copy-users -InfoBasePath "P:\o.pudov\Acc_copy" -SourcePath "\\srv01\repo\Other" -SourceUser "Admin" -SourcePassword "…"
```

`-SourcePath`, `-SourceUser`, `-SourcePassword` описывают хранилище-**источник**. Удалённые пользователи
не копируются; существующие не перезаписываются.
