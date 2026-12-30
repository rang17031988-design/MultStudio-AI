# Contributing / Участие в проекте

**English.** RC4 focuses on existing workflows. A small reproducible editing problem, a corrected translation or a test of recovery after cancellation is useful. A proposed change carries no promise of acceptance, delivery or ongoing support. Start with the [build guide](docs/DEVELOPMENT.md), [architecture](docs/ARCHITECTURE.md), [security guidance](SECURITY.md) and [community expectations](CODE_OF_CONDUCT.md).

**Русский.** В RC4 внимание сосредоточено на существующих функциях. Полезны небольшой воспроизводимый пример ошибки монтажа, исправление перевода или проверка восстановления после отмены. Предложение не гарантирует включения в выпуск, сроков реализации и дальнейшей поддержки. Начните со [сборки](docs/DEVELOPMENT.md), [архитектуры](docs/ARCHITECTURE.md), [безопасности](SECURITY.md) и [правил общения](CODE_OF_CONDUCT.md).

## Local checks / Локальные проверки

After following the [installation guide](docs/INSTALL.md), use a separate test environment. Set `MS_HOME` to an empty writable test folder outside the repository. Keep both network permissions off. In a dedicated PowerShell session with the prepared interpreter, run these checks from the repository root.

После выполнения [инструкции по установке](docs/INSTALL.md) используйте отдельное тестовое окружение. Направьте `MS_HOME` в пустую папку вне репозитория с правом записи. Оставьте оба сетевых разрешения выключенными. В выделенном сеансе PowerShell с подготовленным интерпретатором выполните команды из корня репозитория.

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
python -m multstudio doctor
python tooling/check_docs.py
python -m unittest discover -s tests -v
```

| Change / Изменение | What to check | Что проверить |
|---|---|---|
| Editor / Редактор | Import synthetic media, make an edit, undo, redo, save, reopen and export. Include a regression test for the original failure. | Импортируйте тестовые медиа, внесите правку, отмените и повторите её, сохраните проект, откройте его и выгрузите результат. Добавьте тест исходной ошибки. |
| Playback / Просмотр | Distinguish frame stepping, continuous playback, audio sync and exported content. Record the backend, frame timing, source type and actual output. | Разделяйте покадровый шаг, непрерывное воспроизведение, синхронизацию звука и готовый файл. Укажите механизм воспроизведения, метки времени, тип входа и результат. |
| Connections / Подключения | Use synthetic replies. Test denial, cancellation and unavailable services without credentials. Never submit model weights or personal footage. | Используйте тестовые ответы. Проверьте отказ, отмену и недоступность сервиса без ключей. Не передавайте веса моделей и личные записи. |
| Performance / Производительность | Keep source bytes, codec, scaling, quality and thread count constant. Report encoding and verification separately. | Сохраните одни и те же исходные данные, кодек, масштаб, качество и число потоков. Укажите время кодирования и проверки отдельно. |
| Docs and dependencies / Документация и зависимости | Check English and Russian labels, local links, component provenance and redistribution terms. | Проверьте названия на обоих языках, ссылки, происхождение компонентов и права на распространение. |

**EN.** Describe one user-visible outcome, the actual checks and any omissions. Mark unsupported hardware or missing inputs explicitly. Keep contributions small and retain applicable notices. Submit only material you can license under [MIT](LICENSE) or clearly identify separate compatible terms. Omit profiles, local paths, private media, credentials, generated binaries and recovery files. Report vulnerabilities through [private channels](SECURITY.md).

**RU.** Опишите один наблюдаемый результат, проведённые проверки и пропуски. Отдельно укажите недоступное оборудование и отсутствующие данные. Ограничьте правку одной задачей и сохраните уведомления. Предлагайте только материалы с правом передачи по [MIT](LICENSE) либо явно укажите отдельные совместимые условия. Исключите профили, локальные пути, закрытые медиа, ключи, собранные программы и файлы восстановления. Об уязвимостях сообщайте [закрытым способом](SECURITY.md).

[Components / Компоненты](DEPENDENCIES.md) · [Model terms / Лицензии моделей](MODEL_LICENSES.md) · [Release checks / Выпуск](docs/RELEASE.md)
