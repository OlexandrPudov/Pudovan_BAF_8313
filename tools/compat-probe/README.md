# compat-probe — що платформа 8.3.13 дає в режимі сумісності бази

Довідка 8.3.13 не містить позначок «Доступен, начиная с версии», тому доступність API в
режимі сумісності 8.2.x перевіряється **на самій платформі**.

`ПробаСумісності` — зовнішня обробка. Тіло модуля об'єкта для кожного виклику робить
`Выполнить("Если Ложь Тогда <код> КонецЕсли")` (компіляція) і `Выполнить("<код>")`
(виконання), а результат записує в `tmp\compat-probe\result.txt`. Контрольні рядки:
`СтрЗаменить`/`Найти` мусять бути `ok`, неіснуюча функція — `ERR`.

Результати (8.3.13.1809): UT_copy, `Версия8_2_16` — `result-ut-8.2.16.txt`;
Acc_copy, `Версия8_2_13` — `result-acc-8.2.13-com.txt` (зовнішнє з'єднання) і
`result-acc-8.2.13-client.txt` (товстий клієнт). Рядкові функції 8.3.6 в Acc показують `ok`,
бо це власні функції глобальних модулів конфігурації, а не платформи.

Клієнтський запуск в Acc (звичайний застосунок) працює:

```powershell
& "C:\Program Files (x86)\1cv8\8.3.13.1809\bin\1cv8.exe" ENTERPRISE /F "P:\o.pudov\Acc_copy" /N "<користувач>" /RunModeOrdinaryApplication /Execute "P:\o.pudov\1С8313\tmp\compat-probe\ПробаСумісності.epf" /DisableStartupDialogs /DisableStartupMessages
```
Висновки перенесено в `tools\platform-api-83\compat-since.json` і навичку `1c-compat-8213`.

## Запуск

`.ps1` тут заборонені політикою `AllSigned`, тому все робиться Python-скриптами й
**інлайн**-командами PowerShell (вставити в консоль, не зберігати у файл).

1. Зібрати обробку під базу (ім'я користувача — повне, як у списку користувачів):

```powershell
python .claude\skills\epf-build\scripts\epf-build.py -V8Path "C:\Program Files (x86)\1cv8\8.3.13.1809\bin" `
  -InfoBasePath "P:\o.pudov\Acc_copy" -UserName "Пудов Олександр" -Password "<пароль>" `
  -SourceFile tools\compat-probe\ПробаСумісності.xml -OutputFile tmp\compat-probe\ПробаСумісності.epf
```

2. Виконати через зовнішнє з'єднання (COM). Клієнтський запуск `/Execute` не годиться:
   база показує стартові діалоги й зависає.

```powershell
$BF=[Reflection.BindingFlags]; $c=New-Object -ComObject V83.COMConnector
$conn=$c.Connect('File="P:\o.pudov\Acc_copy";Usr="Пудов Олександр";Pwd="<пароль>";')
$edp=[System.__ComObject].InvokeMember('ExternalDataProcessors',$BF::GetProperty,$null,$conn,$null)
$null=[System.__ComObject].InvokeMember('Create',$BF::InvokeMethod,$null,$edp,@("P:\o.pudov\1С8313\tmp\compat-probe\ПробаСумісності.epf",$false))
Get-Content P:\o.pudov\1С8313\tmp\compat-probe\result.txt -Encoding UTF8
```

`InvokeMember` потрібен, бо в COM-об'єктів 1С немає бібліотеки типів і звичайне
`$conn.ExternalDataProcessors` повертає `$null`.

Зовнішнє з'єднання — серверний контекст: клієнтські `Показать…`/`ОписаниеОповещения`/`Начать…`
там завжди «не определены». Їх перевіряє `1cv8 DESIGNER /CheckModules -ThinClient` (керовані форми)
або `-ThickClientOrdinaryApplication` (звичайний застосунок) на коді, що їх містить.
