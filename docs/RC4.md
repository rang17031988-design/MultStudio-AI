# MultStudio AI 2.0 RC 4

[English quick start](../README.md) · [Старт на русском](../README.ru.md) · [Changes / Изменения](../CHANGELOG.md)

## English

The RC 4 candidate targets publication as source. Core setup creates a local virtual environment with four pinned wheels. An offline install, import, split, undo, project save and reopen, preview and MP4 export were exercised on Windows x64. The preview captures used Qt's offscreen platform. A fresh Windows image and a physical double click remain unverified.

When a background worker cannot start, the editor returns control. Diagnostics distinguish some memory and DLL errors. Simulating resource failures cannot establish the lowest RAM requirement. Save before large exports and keep free space for temporary files.

The [optional OpenCV build](BUILD-RC4.md) is needed for computer vision. Additional engines, models, keys and FFmpeg are supplied by the user. Compatibility tests against a local test endpoint do not demonstrate live cloud access. Check [connections](CONNECTIONS.md) and [distribution terms](DISTRIBUTION.md).

## Русский

Кандидат подготовлен к выпуску в виде исходников. Базовая установка создаёт локальное окружение и сверяет четыре пакета. В Windows x64 проверены автономная установка, импорт, разрез, отмена, сохранение, повторное открытие, просмотр и экспорт MP4. Снимки получены через внеэкранный режим Qt. Чистый образ Windows и физический двойной щелчок не проверены.

При отказе фонового потока редактор возвращает управление. Диагностика различает некоторые ошибки памяти и загрузки библиотек. Имитация отказов не задаёт минимальный объём памяти. Сохраняйте работу и оставляйте место для временных файлов.

Для компьютерного зрения понадобится [локальная сборка OpenCV](BUILD-RC4.md). Дополнительные движки, модели, ключи и FFmpeg выбирает пользователь. Локальные тесты протокола не подтверждают доступ к облаку. См. [подключения](CONNECTIONS.md) и [условия распространения](DISTRIBUTION.md).

[Historical RC 3 notes / История RC 3](RC3.md)
