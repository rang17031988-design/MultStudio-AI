# Security / Безопасность

**RC4 is for local evaluation with trusted inputs.** Check [distribution restrictions](LICENSE_AUDIT.md) and [components](DEPENDENCIES.md) for the exact build. No supported maintenance window or response deadline has been announced.

**RC4 предназначен для локальной проверки на доверенных файлах.** Проверьте [ограничения выпуска](LICENSE_AUDIT.md) и [компоненты](DEPENDENCIES.md) именно вашей сборки. Период поддержки и срок ответа не установлены.

## Report privately / Закрытое сообщение

**EN.** For a suspected vulnerability, use [GitHub private vulnerability reporting](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately) if the repository offers it, or a verified private contact supplied by the maintainer. If neither exists, request a private reporting channel without publishing technical details. Keep sensitive information out of public issues, discussions and pull requests.

Report the editor version, package type, affected component, operating system and impact. Use the smallest safe synthetic example possible. Exclude credentials, live media, project folders, usernames, complete logs and environment dumps. If a key might be exposed, revoke it with the provider and remove the saved key locally. Maintain a record of the affected version without copying the secret.

**RU.** Если предполагаете уязвимость, используйте [закрытое сообщение GitHub](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately), когда оно включено в репозитории, или проверенный закрытый контакт владельца. Если канала нет, запросите его без технических подробностей. Не публикуйте конфиденциальную информацию в обращениях, обсуждениях и предложениях изменений.

Укажите версию редактора, тип установки, компонент, ОС и последствия. Используйте минимальный безопасный пример с вымышленными данными. Уберите ключи, личные медиа, папки проектов, имена пользователей, полные журналы и дампы окружения. При подозрении на утечку отзовите ключ у поставщика и удалите сохранённый ключ в редакторе. Зафиксируйте затронутую версию без копирования секрета.

## Safe operation / Безопасная работа

| Area / Область | English | Русский |
|---|---|---|
| Startup / Запуск | Use the complete package, a trusted installation of Microsoft Visual C++ x64 and a trusted FFmpeg on PATH. Keep Windows system DLLs intact. A matching version or file hash alone does not establish provenance. | Используйте полную сборку, проверенную среду Microsoft Visual C++ x64 и доверенный FFmpeg в PATH. Не меняйте системные DLL Windows. Одного совпадения версии или хеша недостаточно для проверки происхождения. |
| Local tools / Локальные инструменты | Run as a normal user. External executables and codecs run with user permissions. Filtering environment variables does not isolate a process. Recheck a changed binary and its model files before reconnecting. | Работайте без повышения прав. Внешние программы и кодеки получают права пользователя. Фильтрация переменных среды не изолирует процесс. После обновления перепроверьте программу и файлы модели до подключения. |
| Projects / Проекты | Use trusted local projects, media, recipes and tables. Review file associations, prices and model proposals. Never execute instructions copied from a caption, project or generated response. | Открывайте доверенные локальные проекты, медиа, шаблоны и таблицы. Сверяйте соответствия файлов, цены и предложения модели. Не выполняйте инструкции из титров, проекта или сгенерированного ответа. |
| Recovery / Восстановление | Keep originals separate from outputs. Treat profiles, snapshots, receipts, transcripts, error details and temporary files as sensitive. Inspect metadata before sharing. | Храните исходники отдельно от результата. В профилях, снимках, сведениях об экспорте, расшифровках, подробностях ошибок и временных файлах возможны личные данные. Перед передачей проверьте метаданные. |

## Connections / Подключения

**EN.** The built-in adapters start with cloud and loopback access off. They require consent for each operation. The cloud client uses direct HTTPS. Loopback uses local HTTP. The adapters reject redirects and do not inherit HTTP proxy settings, retry automatically or send a failed task to another provider. A local server can still forward requests. Check the full text, destination and tariff. Keep secrets in the key field only. Stored keys use Windows Credential Manager. A compromised session can still expose credentials.

**RU.** Доступ к облаку и серверу на компьютере изначально выключен. Для каждой операции адаптер запрашивает согласие. Облако использует прямое соединение HTTPS, локальный сервер — HTTP на этом компьютере. Адаптеры отклоняют перенаправления, не наследуют настройки HTTP-прокси, не повторяют запрос автоматически и не перенаправляют его другой модели при ошибке. Локальный сервер может передавать сведения дальше. Проверьте полный текст, адрес и тариф. Секреты вводите только в поле ключа. Для хранения используется Диспетчер учётных данных Windows. При компрометации сеанса ключи всё равно могут оказаться доступны посторонним.

[Privacy / Конфиденциальность](PRIVACY.md) · [Connections / Подключения](docs/CONNECTIONS.md) · [Troubleshooting / Решение проблем](docs/FAQ.md)
