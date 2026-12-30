# MultStudio AI 2.0.0rc3

**Local release candidate / Локальный кандидат на выпуск** · [Install / Установка](INSTALL.md) · [First project / Первый проект](USER_GUIDE.md)

## English

RC3 focuses on startup, preview accuracy and distribution checks. **Public distribution is on hold.** The current target is Windows x64, CPython 3.14.11 and Qt 6.12.1. Install the Microsoft Visual C++ x64 runtime separately. Version 14.51.36247 was checked on the evaluation machine. FFmpeg 8+ and FFprobe are external tools.

### Startup

A compatibility test paired Qt6Widgets.dll 6.12.0 with a Qt 6.12.1 set. Windows could not resolve a required procedure. That specific failure was not observed with the matching set. The packaged launcher now checks for selected runtime files and verifies Qt versions before the interface loads. It also checks loaded components for unexpected paths. Restore a complete, compatible package in a fresh folder if a mismatch is reported. Leave Windows system DLLs intact.

### Playback

A short variable-frame-rate sample with B-frames exposed an early end to continuous playback in Qt FFmpeg. The original test displayed 11 of 14 frames. A bounded in-memory preview copy with adjusted timing tables displayed 14 of 14 in the targeted check. The original media stays unchanged. The path only considers eligible local MP4, MOV and M4V files up to 16 MiB under Qt FFmpeg. Other inputs use the regular player path. The Windows package selects the native Windows backend.

This test covers one playback case. Frame stepping, audio sync and exported frame counts need separate checks. Offscreen checks cannot establish what a physical display or speaker reproduces.

### Connections and components

**Ctrl+Alt+M** opens [AI models and connections](CONNECTIONS.md). Local editing needs no API key. Both network permissions start disabled. Confirm each request separately and check provider charges. See the [dependency register](../DEPENDENCIES.md) and [distribution review](../LICENSE_AUDIT.md) for the actual OpenCV build, embedded codecs, notices and remaining conditions. A version number alone cannot establish what a binary contains.

## Русский

В RC3 проверяются запуск, точность предпросмотра и условия распространения. **Публичный выпуск приостановлен.** Целевая среда — Windows x64, CPython 3.14.11 и Qt 6.12.1. Microsoft Visual C++ x64 устанавливается отдельно. На проверочном компьютере использовалась версия 14.51.36247. FFmpeg 8+ и FFprobe нужны как внешние программы.

### Запуск

В пробе совместимости Qt6Widgets.dll 6.12.0 использовалась вместе с библиотеками Qt 6.12.1. Windows не смогла найти необходимую процедуру. С согласованным комплектом эта ошибка не наблюдалась. Теперь программа запуска сборки проверяет наличие основных файлов среды и версии Qt до загрузки интерфейса. Дополнительно сверяется, откуда загружены библиотеки. При сообщении о несовместимости восстановите полный согласованный комплект в новой папке. Оставьте системные DLL Windows без изменений.

### Воспроизведение

На коротком примере с переменной частотой и B-кадрами непрерывное воспроизведение в Qt FFmpeg завершалось раньше времени. В исходной проверке отобразились 11 кадров из 14. С ограниченной копией для предпросмотра и уточнёнными таблицами времени отобразились все 14 кадров. Копия создаётся в памяти, исходный файл остаётся прежним. Обработка применяется только при выполнении условий для локальных MP4, MOV и M4V размером до 16 МиБ при использовании Qt FFmpeg. Остальные файлы воспроизводятся обычным способом. Сборка для Windows использует системный механизм воспроизведения.

Результат относится к одному примеру. Для покадрового шага, синхронизации звука и количества кадров на выходе нужны отдельные проверки. Фоновая автоматизация не подтверждает качество вывода на физический дисплей или динамики.

### Подключения и компоненты

**Ctrl+Alt+M** открывает [«Нейросети и подключения»](CONNECTIONS.md). Для локального монтажа ключ не нужен. Оба сетевых разрешения изначально выключены. Перед каждым запросом требуется отдельное подтверждение. Проверьте стоимость у поставщика. Фактический вариант OpenCV, встроенные кодеки, уведомления и ограничения проверяйте по [реестру зависимостей](../DEPENDENCIES.md) и [аудиту выпуска](../LICENSE_AUDIT.md). Номер версии сам по себе не подтверждает состав бинарного файла.

[Previous candidate / Предыдущая версия](RC2.md) · [Release procedure / Процедура выпуска](RELEASE.md) · [Troubleshooting / Решение проблем](FAQ.md)
