# EUSignCP: перевірені на практиці відомості

Бібліотека: `EUSignCP.dll` з «ІІТ Користувач ЦСК-1» (папка `Certificate Authority-1.3\End User`), x86, експорт функцій за іменами `EU…`.
Усі функції — `WINAPI` (stdcall). Коди помилок — `DWORD` (0 = успіх); опис — `EUGetErrorDesc(code)` (ANSI, cp1251).

## Прототипи, що використовує IitSign

| Функція | Прототип (скорочено) |
|---|---|
| `EUSetUIMode` | `void (BOOL bUIMode)` — викликати **до** `EUInitialize` з `FALSE`: помилки повертаються кодами, без діалогів |
| `EUInitialize` / `EUFinalize` | `DWORD ()` / `void ()` — читає збережені налаштування (реєстр) |
| `EUGetErrorDesc` | `PSTR (DWORD)` — пам'ять бібліотеки, не звільняти |
| `EUSetRuntimeParameter` | `DWORD (PSTR name, PVOID value, DWORD len)` — `"SignType"` = DWORD 1/4/8/16, довжина 4 |
| `EUSetTSPSettings` / `EUGetTSPSettings` | `DWORD (BOOL use, PSTR addr, PSTR port)` / `(PBOOL, PSTR, PSTR)` |
| `EUGetModeSettings` | `DWORD (PBOOL pbOfflineMode)` |
| `EUCtxCreate` / `EUCtxFree` | `DWORD (PVOID *ctx)` / `void (PVOID)` |
| `EUCtxReadPrivateKeyBinary` | `DWORD (ctx, PBYTE key, DWORD len, PSTR password, PVOID *privKeyCtx, PEU_CERT_OWNER_INFO info)` |
| `EUCtxFreePrivateKey` | `void (PVOID privKeyCtx)` |
| `EUCtxSignData` | `DWORD (privKeyCtx, DWORD algo, PBYTE data, DWORD len, BOOL external, BOOL appendCert, PBYTE *sign, PDWORD signLen)`; пам'ять підпису — `EUFreeMemory` |
| `EUFreeMemory` | `void (PBYTE)` |

- `algo`: `EU_CTX_SIGN_DSTU4145_WITH_GOST34311 = 1`, `RSA_WITH_SHA = 2`, `ECDSA_WITH_SHA = 3`, `DSTU4145_WITH_DSTU7564 = 4`.
- `SignType`: `BES = 1`, `CADES_T = 4`, `C = 8`, `X_LONG = 16`, `X_LONG_TRUSTED = 128`.
- `external = TRUE` → підпис окремо від даних (detached, потрібен «Вчасно»); `appendCert = TRUE` — сертифікат підписувача всередині.
- `EU_CERT_OWNER_INFO` (x86): `BOOL bFilled; PSTR pszIssuer; pszIssuerCN; pszSerial; pszSubject; pszSubjCN; …` — вказівники по 4 байти
  (зміщення `+4` — ЦСК, `+8` — його реквізити). Достатньо буфера 256 байт, обнуленого перед викликом.

## Інші корисні функції (прототипи — у Додатку А)

`EUCtxVerifyData`/`EUVerifyData` (перевірка підпису), `EUGetSignerInfo`, `EUGetSignTimeInfo`, `EUCtxGetOwnCertificate`,
`EUGetCertificateInfoEx`, `EUCtxEnvelopData`/`EUCtxDevelopData` (шифрування), `EUCtxHashData`, `EUCtxSignHash`,
`EUSetFileStoreSettings`/`EUGetFileStoreSettings` (сховище сертифікатів, зараз `C:\My Certificates and CRLs 13`),
`EUSetOCSPSettings`, `EUSetModeSettings(BOOL offline)`.

## Коди помилок (виявлені)

| Код | Назва | Опис |
|---|---|---|
| `0x18` | `EU_ERROR_BAD_PRIVATE_KEY` | невірний пароль чи пошкоджений ключ |
| `0x2` | — | «Невірний параметр» (з `EUCtxSetParameter("SignType")`; параметр глобальний — `EUSetRuntimeParameter`) |

Решта — через `EUGetErrorDesc`. Повна таблиця — у Додатку А, розділ «А.2 Коди помилок».

## Ключ користувача

У базі УТ — регістр відомостей `НастройкиОбменаЕТТН` (поля `Подпись` — двійкові дані файлу ключа, `ИмяФайлаКлюча`, `СрокДействияКлюча`,
`ХешКлюча`). Тестовий ключ — контейнер PKCS#12 `…ZS2` (ДСТУ 4145 + ГОСТ 34.311, видавець «ЦСК «Україна»»); пароль — у пам'яті Claude, не в репозиторії.

## Перевірка підпису

Підпис у «Вчасно» приймається, якщо: CAdES, detached, байти XML без змін (`ПолучитьXML`), сертифікат підписувача за ЦСК з переліку ІІТ;
після `POST /ttns/{id}/signatures` опитувати `task_status` (`done`/`failed`). Перевірено 14.12.2026 на `BI.00031607`: `done`, «Подписано».
