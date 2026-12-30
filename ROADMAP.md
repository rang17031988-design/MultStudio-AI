# Release criteria / Критерии выпуска · RC4

This checklist covers the current candidate. It carries no delivery dates, new feature commitments or promise of continuing support.

Список относится к текущему кандидату. Обязательства по срокам, новым функциям и постоянной поддержке не предусмотрены.

| Area / Область | Evidence to review | Что проверить |
|---|---|---|
| Source / Исходники | Inspect history, licence scope, names, graphic assets, links and sensitive data in the exact snapshot and repository. | Сверить историю, лицензии, названия, графику, ссылки и чувствительные данные в выбранном снимке и репозитории. |
| Runtime / Компоненты | Identify the actual Python, Qt, OpenCV, codec and runtime files. Check advisories, notices, corresponding source and replacement of compatible components. | Установить фактический состав Python, Qt, OpenCV, кодеков и библиотек. Проверить предупреждения, лицензии, доступность исходников и замену совместимых компонентов. |
| Windows | Evaluate startup in a clean environment, installation, removal, offline use, scaling, keyboard access, display and speaker output. Separate matched and intentionally mixed library tests. | Проверить запуск в чистой системе, установку и удаление, работу без сети, масштабирование, клавиатуру, дисплей и динамики. Отдельно рассмотреть совместимый и намеренно смешанный комплект библиотек. |
| Media / Медиа | Check variable-rate playback, seeking, audio sync, long clips, recovery after interruption and the decoded export. Record input limits. | Проверить переменную частоту кадров, перемотку, синхронизацию звука, длинные клипы, восстановление после прерывания и декодирование готового файла. Указать ограничения входных данных. |
| Optional tools / Дополнительные средства | Confirm consent, cancellation, missing-model behaviour and availability per provider. Label synthetic tests separately. | Проверить подтверждение, отмену, отсутствие модели и доступность каждого поставщика. Отдельно отметить тестовые ответы. |
| Packages and examples / Поставки и примеры | Review the source archive, installer, Portable and each public example independently. Confirm rights and metadata before sharing. | Оценить исходный архив, установщик, Portable и каждый демонстрационный материал отдельно. Уточнить права и метаданные до передачи. |

[RC4 notes / Изменения](docs/RC4.md) · [Release procedure / Процедура](docs/RELEASE.md) · [Distribution review / Аудит](LICENSE_AUDIT.md)
