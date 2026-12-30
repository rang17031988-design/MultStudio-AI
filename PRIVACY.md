# Данные и подключения / Data and connections · RC4

[Настройка подключений / Configure connections](docs/CONNECTIONS.md) · [Безопасность / Security](SECURITY.md)

## Русский

**Для монтажа учётная запись не нужна.** Импорт, обычный монтаж и экспорт работают локально. В новом профиле оба разрешения для API выключены. Облачные подключения и доступ к серверу на компьютере включаются отдельно в «Нейросети и подключения» (Ctrl+Alt+M). Изменение разрешений сохраняется сразу. Команда «Автономно» выключает оба разрешения для новых запросов. Сохранённые подключения и ключи остаются.

### Что получает выбранный сервер

Перед каждым запросом редактор просит отдельное подтверждение. Сверьте адрес, модель и содержимое. Для длинного текста откройте подробности. Отказ выбран по умолчанию.

| Действие | Содержимое |
|---|---|
| Получить список моделей | GET без текста проекта. Сервер может получить введённый или уже сохранённый ключ. У ComfyUI доступен только список контрольных точек. |
| Проверить задачу | POST с моделью, инструкцией, встроенным примером и параметрами генерации. Возможна плата. |
| Выполнить задачу | POST с моделью, инструкцией, параметрами и текстом задачи. Для перевода субтитров передаются реплики и направление перевода. Время реплик остаётся в редакторе. |

Текстовые адаптеры поддерживают сценарий, анализ текста, команды монтажу, план сцен и перевод. Файлы проекта, видео, изображения и звук к этим запросам не прикрепляются. Всё, что вы вставили в текст, включая имена и пути, может попасть получателю. Если указан ключ, он передаётся в заголовке авторизации. Сервер также видит обычные сетевые данные, в том числе адрес отправителя. Перед отправкой удалите секреты и проверьте права на передачу текста.

Для облака используется прямое HTTPS-соединение с проверкой сертификата. Адаптер не использует настройки HTTP-прокси, не следует перенаправлениям и не повторяет запрос автоматически у этого или другого поставщика. Локальный API использует HTTP на обратном адресе компьютера. Такой сервер может вести журнал и передавать сведения дальше. Проверьте [условия поставщика](MODEL_LICENSES.md), место обработки, хранение и тариф. Ответ, тайм-аут или отмена не позволяют судить об удалении данных на сервере.

### Что остаётся на компьютере

* Даже в Portable настройки и восстановление находятся в локальном профиле приложения. Другое расположение можно задать переменной `MS_HOME`. В `settings.json` могут быть пути к инструментам. В `sessions` остаются снимки восстановления. В `errors.log` редактор записывает время и код ошибки.
* В `connections.json` хранятся адреса, поставщики, имена моделей и подключений, назначения, разрешения, проверенные задачи и идентификаторы сохранённых ключей. Вводите секрет только в поле ключа. Для сохранения используется [Диспетчер учётных данных Windows](https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentialw). Записи открытым текстом в файл при недоступности хранилища нет.
* Чтобы удалить ключ, выберите «Убрать сохранённый ключ» и сохраните изменение либо удалите подключение в редакторе. Сделайте это до удаления или перемещения профиля. При необходимости отзовите ключ у поставщика. Удаление программы само по себе не очищает профиль, системное хранилище, проекты или данные поставщика.
* Проекты, резервные копии, ответы моделей, прокси, временные файлы и экспорт могут содержать личные данные. Перед передачей проверьте копию и метаданные. Не прикладывайте к сообщениям об ошибках профиль, ключи или необработанные журналы.

Сборка, установка пакетов из исходников и открытие внешних ссылок могут использовать сеть независимо от настроек редактора. Для сторонних программ, кодеков, локальных моделей и служб ОС действуют их собственные настройки. В редакторе нет рекламного SDK, продуктовой аналитики и фоновой загрузки моделей.

## English

**Editing requires no account.** Import, ordinary editing and export run locally. A new profile starts with both API permissions off. Cloud and loopback access have separate controls in AI models and connections (Ctrl+Alt+M). Permission changes persist immediately. Offline turns off both permissions for new requests. Saved connections and credentials remain.

### What the selected server receives

Each request needs a separate confirmation. Check the destination, model and content. Open the details for long text. The default response is No.

| Action | Content |
|---|---|
| List models | GET with no project text. The server may receive the key currently entered or a stored key. ComfyUI supports checkpoint listing only. |
| Test a task | POST containing the model, instructions, built-in example and generation parameters. Charges may apply. |
| Run a task | POST containing the model, instructions, parameters and task text. Caption translation sends cue text and the target language. Timing stays in the editor. |

Text adapters support scripts, text analysis, editing commands, shot lists and translation. These requests attach no project files, videos, images or audio. Anything pasted into text, including names and paths, can reach the recipient. A configured key travels in an authentication header. The server also sees ordinary network metadata such as the source IP. Remove secrets and verify permission to transmit the text before sending.

Cloud calls use direct HTTPS with certificate validation. The adapter does not use HTTP proxy settings, follow redirects, retry automatically or forward a failed request to another provider. Local API calls use HTTP over loopback. A local server can log or relay data. Check [provider terms](MODEL_LICENSES.md), processing location, retention and pricing. A reply, timeout or cancellation gives no assurance of remote deletion.

### What stays on the computer

* Preferences and recovery data live in the local application profile, including in Portable mode. `MS_HOME` can override its location. `settings.json` can hold tool paths. Recovery snapshots live under `sessions`. The editor records timestamps and error codes in `errors.log`.
* `connections.json` stores addresses, providers, model and connection names, task assignments, permissions, verified tasks and credential handles. Enter secrets only in the key field. Saved keys use [Windows Credential Manager](https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentialw). There is no plaintext file fallback if the vault is unavailable.
* Select Remove saved key and save, or remove the connection in the editor. Do this before moving or deleting the profile. Revoke the key with the provider if needed. Uninstalling alone does not clear the profile, system credentials, projects or provider records.
* Projects, backups, model responses, proxies, temporary files and exports may contain personal data. Inspect a copy and its metadata before sharing. Omit profiles, keys and raw logs from issue reports.

Building, installing packages from source and opening external links may use the network independently of editor settings. External tools, codecs, local engines and operating system services have their own settings. The editor includes no advertising SDK, product analytics or background model downloader.
