# Requirements and troubleshooting / Требования и решение проблем

[Install / Установка](INSTALL.md) · [First project / Первый проект](USER_GUIDE.md) · [Build guide / Сборка](DEVELOPMENT.md) · [RC4](RC4.md)

## Windows x64

| Component / Компонент | English | Русский |
|---|---|---|
| System / Система | Windows x64. The evaluation environment used 16 GB of RAM and a 4 GB NVIDIA laptop GPU. A hardware minimum and other operating systems have not been qualified. | Windows x64. В проверочной конфигурации использовались 16 ГБ оперативной памяти и мобильная видеокарта NVIDIA с 4 ГБ. Минимальные требования и другие ОС не подтверждены. |
| Microsoft runtime / Среда Microsoft | Install [Microsoft Visual C++ x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170) separately. Version 14.51.36247 was checked. Follow Microsoft guidance for a compatible supported version. | Отдельно установите [Microsoft Visual C++ x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170). Проверена версия 14.51.36247. Для выбора совместимой поддерживаемой версии следуйте рекомендациям Microsoft. |
| Media / Медиа | Install [FFmpeg](https://ffmpeg.org/download.html) 8+ and FFprobe on a trusted PATH. Available encoders, filters and drivers determine actual format support. | Установите [FFmpeg](https://ffmpeg.org/download.html) 8+ и FFprobe из доверенного источника. Программы должны быть доступны через PATH. Поддержка форматов зависит от кодеков, фильтров и драйверов. |
| Source / Исходный код | The RC4 build environment uses [CPython 3.14.11](https://www.python.org/downloads/release/python-31411/) x64 and Qt 6.12.1. Use the exact dependencies in the [build guide](DEVELOPMENT.md). Portable and Setup include the Python runtime. | Для сборки RC4 используются [CPython 3.14.11](https://www.python.org/downloads/release/python-31411/) x64 и Qt 6.12.1. Выбирайте зависимости из [руководства по сборке](DEVELOPMENT.md). В Portable и Setup интерпретатор Python входит в комплект. |
| Storage / Место на диске | Allow space for media, proxies, temporary files, exports and any [optional models](SIZES.md). Test one short sequence first. | Оставьте место для исходников, прокси, временных файлов, экспорта и [дополнительных моделей](SIZES.md). Сначала проверьте короткий монтаж. |

## Startup / Запуск

**Source.** If the Qt import fails, check Python 3.14 x64, the VC++ runtime and the four locked wheels in a new directory. Do not mix local DLLs with an extracted runtime. If memory is low, save the project, reduce concurrent operations and try a shorter preview. A message naming a DLL can also indicate missing dependencies.

**Исходники.** При ошибке импорта Qt проверьте Python 3.14 x64, среду VC++ и четыре пакета в новой папке. Не смешивайте библиотеки разных выпусков. При нехватке памяти сохраните проект, сократите параллельную обработку и попробуйте короткий просмотр. Имя DLL в сообщении может указывать и на недостающие зависимости.

**A required procedure cannot be found in Qt6Widgets.dll.** Close the editor. Extract the full Portable archive into a new empty directory or install the complete matching package in a fresh location. Keep `_internal` together with the executable. Mixing a 6.12.0 Widgets library with a 6.12.1 set caused this symptom in one compatibility test. Other startup failures can have different causes. If the diagnostic names a Microsoft runtime file, check the installed x64 runtime. Do not copy individual DLLs from unrelated applications or replace system files.

**Не найдена процедура в Qt6Widgets.dll.** Закройте редактор. Распакуйте весь Portable в новую пустую папку или заново установите полный согласованный комплект в отдельный каталог. Сохраните `_internal` рядом с программой. В одной проверке совместимости причиной было сочетание Widgets 6.12.0 и комплекта 6.12.1. У других ошибок запуска возможны иные причины. Если диагностика указывает на библиотеку Microsoft, проверьте установленную среду x64. Не копируйте отдельные DLL из других приложений и не заменяйте системные файлы.

**FFmpeg or a codec is missing.** In PowerShell, check the locations and versions below. For a prepared source environment, `python -m multstudio doctor` also checks selected encoders and filters. A successful check does not cover every file or GPU.

**Не найден FFmpeg или кодек.** В PowerShell проверьте расположение и версии программ. В подготовленной среде исходников `python -m multstudio doctor` дополнительно проверяет отдельные кодировщики и фильтры. Успешный результат не гарантирует работу любого файла или видеокарты.

```powershell
Get-Command ffmpeg,ffprobe
ffmpeg -version
ffprobe -version
```

## Input and output / Вход и выход

| Category / Категория | Formats / Форматы |
|---|---|
| Video input / Входное видео | MP4, MOV, M4V, AVI, MKV, WebM |
| Image input / Изображения | PNG, JPG, JPEG, WebP |
| Audio input / Звук | WAV, M4A, MP3, FLAC, OGG, AAC |
| Video export / Экспорт видео | MP4 H.264 / H.265 / AV1 · MOV H.264 / H.265 · WebM VP9 / AV1 · MKV H.264 / H.265 / AV1 / VP9 |
| Other exports / Другие форматы | GIF, WAV, MP3 |

**EN.** These are selectable types. Actual support depends on the streams inside the file and local tools. Preserve the source. When a file is damaged, use a known good copy. Verify the resulting export in a separate viewer, including the last frames and audio.

**RU.** Это доступные для выбора типы файлов. Возможность чтения зависит от потоков внутри контейнера и установленных программ. Сохраните оригинал. Для повреждённого файла возьмите заведомо исправную копию. Проверьте готовое видео отдельно, включая последние кадры и звук.

## Resources / Ресурсы

**Templates → Performance / Шаблоны → Производительность**

| Profile / Профиль | CPU fraction for thread selection / Доля при расчёте потоков | Preview target, px / Предпросмотр, пикс. | Frame block target / Блок кадров |
|---|---:|---:|---:|
| Economy / Экономичный | 20% | 360 | 4 |
| Balanced / Сбалансированный | 40% | 640 | 12 |
| Speed / Максимальная скорость | 75% | 720 | 24 |
| Quality / Максимальное качество | 50% | 1080 | 16 |
| Manual / Ручной | 1–32 threads / От 1 до 32 потоков | 240–1920 | 1–48 |

**EN.** The automatic profiles use estimates. Actual thread and block counts can be lower. On a constrained system start with Economy, use a short sequence and run one heavy job at a time. Try H.264 on CPU if a hardware encoder is unavailable. GPU selection cannot accelerate every filter. The optional Windows memory limit applies to committed encoder memory after launch. An export can stop when it runs out.

**RU.** Автоматические профили используют оценки. Фактическое число потоков и размер блока могут снижаться. При нехватке ресурсов начните с экономичного режима, возьмите короткий ролик и выполняйте тяжёлые задачи по очереди. Если аппаратный кодировщик недоступен, попробуйте H.264 на процессоре. Видеокарта ускоряет не все фильтры. Дополнительный лимит Windows ограничивает выделение памяти кодером после запуска. При нехватке памяти экспорт может прерваться.

## Editing / Монтаж

| Symptom / Симптом | English | Русский |
|---|---|---|
| Edits are missing / Не видно правки | Click **Apply**, then **Sequence**. The source view shows the original file. | Нажмите **«Применить»**, затем **«Монтаж»**. В режиме исходника отображается исходный файл. |
| Short preview / Просмотр обрывается | Compare continuous playback, single frames and export. The [RC3 preview adjustment](RC3.md) covers a narrow class of clips. Check the end of the video and sound independently. | Сравните непрерывное воспроизведение, покадровый шаг и готовый файл. [Изменение RC3](RC3.md) относится к отдельным клипам. Проверьте окончание видео и звук отдельно. |
| Missing file / Файл не найден | Keep the project JSON and referenced files in their relative locations. Use **File → Collect project and media** before moving. | Сохраняйте расположение исходников относительно проекта JSON. До переноса используйте **Файл → Собрать папку с исходниками**. |
| Interrupted work / Работа прервана | Try **File → Recover**. Preserve both the last saved project and any `.backup`. [Recovery steps](USER_GUIDE.md). | Попробуйте **Файл → Восстановить**. Сохраните последнюю версию проекта и файл `.backup`, если он есть. [Инструкция](USER_GUIDE.md). |
| Existing output / Такой файл уже есть | Use a fresh name or destination. A batch can reuse verified results when inputs and receipts match. | Укажите другое имя или папку. Пакетный экспорт может использовать проверенный результат при совпадении исходников и записи о выполнении. |
| Missing variants / Не видны варианты | The timeline shows the main edit. Save before rerunning auto edit. Use **Ctrl+E** to export variants. | На шкале показан основной монтаж. Сохраните его до следующего автомонтажа. Для экспорта вариантов нажмите **Ctrl+E**. |
| Caption highlighting / Подсветка титров | A changed phrase or missing word timings can leave a plain caption. Review [speech timing](SPEECH.md). | При изменённой фразе или отсутствии времени слов могут остаться обычные титры. Проверьте [тайминг речи](SPEECH.md). |
| Missing model / Модель не найдена | Check the [local files](MODELS.md), engine and available memory. **Ctrl+Alt+M** opens [connections](CONNECTIONS.md). Only confirm a request after reviewing the recipient, text and cost. | Проверьте [локальные файлы](MODELS.md), движок и свободную память. **Ctrl+Alt+M** открывает [подключения](CONNECTIONS.md). Перед подтверждением запроса проверьте получателя, текст и тариф. |

[Privacy / Данные](../PRIVACY.md) · [Security / Безопасность](../SECURITY.md) · [Release limits / Условия выпуска](../LICENSE_AUDIT.md)
