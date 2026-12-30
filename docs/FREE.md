# MultStudio AI 2.0 · Editing tools / Монтаж

## Русский

### Новое в 4.5

**Два языка в проекте.** В меню «Речь и текст» откройте «Дорожки субтитров». Включите вторую, дайте дорожкам названия и сделайте вторую активной для импорта либо правки. Экспорт SRT, озвучка и команды редактирования относятся к активной дорожке. При экспорте видео можно одновременно показать оба языка, скрыть один или выбрать чистую версию. Новые поля проекта требуют версии от 4.5. Сохраните копию исходного монтажа для работы в старой версии.

При проверке перевода редактор предлагает сохранить оригинал на свободной дорожке. После ошибки запустите тот же перевод в открытом проекте. В памяти остались успешно обработанные строки. Изменённые строки пересчитываются. Смена модели или языка, выход из просмотра готового перевода и закрытие проекта очищают эту память.

**Быстрая правка.** Команда «Надпись у курсора» добавляет или перемещает фразу. Интервалы в ASS округляются до сотых секунды, при 120 кадрах в секунду некоторые позиции недоступны. «Свойства выбранных клипов» применяет отмеченные параметры к произвольному набору клипов с одной отменой.

**Интервью.** В меню «Студия» откройте «Короткая версия интервью». Выберите лимит в секундах, закрепите обязательные реплики и нажмите «Автоподбор». Сверьте смысл и границы в списке. Редактор распознаёт вопросы и ответы по пунктуации. При разрезе фразы без меток слов на любой дорожке выберите фразу целиком.

**Проба голоса.** Подключите доверенный Piper и голос с соседним файлом JSON. В «Речь и текст» откройте «Проба озвучки», укажите темп и до 140 символов. Прослушайте образец и закройте окно. Шкала останется прежней. Для отдельной среды CPython 3.11 x64 на Windows доступен [список пакетов с контрольными суммами](piper-win311.txt). Движки и веса в установщик не входят.

**Резервный кодер.** Включите в окне экспорта переход на CPU при отказе запуска аппаратного H.264. Он применяется один раз до начала обработки. После появления записанных данных или признаков продвижения автоматического повтора нет. Перед использованием сверяйте совместимость драйвера с выбранным кодером.

### Изменения 4.4

* **Кисть и переход.** Выберите видеоклип на верхней дорожке. Закрасьте кистью нужную область первого кадра. Правая кнопка убирает последний штрих. Длительность 0 оставляет статичную маску, положительная длительность открывает слой по порядку штрихов. Координаты привязаны к кадру. Для движущихся предметов используйте отдельное отслеживание. Перед разрезом дождитесь конца перехода на шкале. «Сбросить» и «Применить» снимают маску.
* **Тайминг слов.** Расставьте границы в таблице по секундам. В предпросмотре монтажа F6 и F7 ставят начало и конец слова, F8 переключает воспроизведение. Ctrl+Z отменяет всю правку фразы. При шумоподавлении редактор компенсирует задержку фильтра 25 мс. Перепроверьте стыки, если проект создавался в старой версии.
* **Экспорт.** Выберите CPU, укажите, например, mp4,webm и включите два формата одновременно. Нужны свободная память, потоки и место на диске. При недостатке ресурсов, режиме экономии или кэше отдельных сцен редактор обрабатывает файлы по очереди. В настройках производительности Windows есть отдельное ограничение выделяемой памяти FFmpeg после запуска кодера. Бюджет пары делится между процессами. Остальная программа, видеопамять и внешние модели учитываются отдельно. При ошибке кодера можно перейти к его последней отметке в совпадающем монтаже. Место ошибки иногда отличается от этой позиции.
* **Перенос.** После копирования папки откройте «Проверить копию проекта…» и выберите Project.json. Проверяются описание проекта, варианты, исходники и таблицы цвета. Сверка помогает обнаружить повреждение файлов. Подлинность автора она не устанавливает. Для пересчёта готового проекта с новыми фильтрами выберите другую выходную папку.
* **Локальные модули.** В окне «Модели и оборудование» выберите нужную модель. Общие файлы входят в итог один раз. Для Piper RU расчёт охватывает полный набор из семи пакетов для чистого CPython 3.11 x64 без самого Python.
* **RIFE.** Для Windows x64 доступна проба удвоения частоты кадров. Распакуйте [официальный выпуск 20221029](https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029). В меню «Удвоить частоту кадров · RIFE…» укажите rife-ncnn-vulkan.exe рядом с vcomp140.dll и папкой rife-v4.6. Подтвердите проверку, сравните контуры на пробе до секунды и только затем сохраните MKV в медиатеку. Сохраняется длительность фрагмента с округлением по кадрам. На резкой склейке последний кадр удерживается. У перекрывающихся предметов возможны искажения. Нужен Vulkan и доступная диагностика памяти NVIDIA. Выбирайте исходник без поворота, постоянные 1–60 кадр/с, SDR 8 бит, до 1080p и до 1800 кадров. Скорость 1×, без эффектов. Сохраняется первая звуковая дорожка в PCM 48 кГц стерео. Проверьте свободное место перед записью FFV1.

Для клипов до 120 секунд редактор уточняет найденные резкие склейки по меткам времени FFmpeg, если доступны scdet и metadata. Для длинных записей остаётся экономичный анализ двух кадров за секунду. Предложенные точки проверьте перед экспортом.

Приложение работает локально. Подписка, ключ активации и учётная запись не требуются. Все доступные редактору форматы и разрешения, включая 4K, открыты бесплатно. Водяной знак добавляется только по вашему выбору в настройках бренда. Для обработки нужны совместимые FFmpeg и FFprobe. Локальные модели и голоса подключаются отдельно. Перед использованием проверьте лицензию конкретных весов, голоса и исходных материалов.

### От таблицы до двух видео на товар

1. Сохраните таблицу CSV в UTF-8 или XLSX без макросов и формул. Обязательные столбцы — id, name и price. Для первого опыта используйте строки A01,Синий шар,150 и A02,Красный шар,170.
2. Поместите рядом медиафайлы A01.png и A02.mp4. Сохраните начальные нули артикулов в Excel как текст. Проверьте сопоставление каждой строки в каталоге.
3. Выберите оба формата для всех товаров. Проверьте смысл и расположение текста, прежде чем запускать пакетный экспорт в отдельную папку.

### Четыре полезных операции

- Выделите звук на отдельной нижней дорожке. В меню речи выберите «Синхронизировать звук…», затем запись камеры. Оцените предлагаемый сдвиг перед применением. Анализ использует первые 45 секунд и ищет сдвиг в пределах 12 секунд. Сходная речь или хлопок нужны в обоих источниках. Тишина, повторяющиеся ритмы и сильный дрейф непригодны. При выходе за начало шкалы корректируется точка входа записи. Исходный файл сохраняется.
- Скопируйте один параметр эффекта, выберите клип и вставьте параметр на клип либо на его дорожку. Массовое действие отменяется одним шагом.
- Сдвиньте реплики в миллисекундах вместе с отметками слов. Отрицательный сдвиг переносит текст раньше. Сдвиг за границы видео отклоняется.
- Запросите «Вертикально без обрезки» или «Убери щелчки». Для смягчения стыков применяются звуковые огибающие до 5 мс. Это не удаляет шум внутри записи.

### Длинные очереди

Выберите интервалы в секундах, например 0-5; 8-12. Укажите форматы через запятую. Режим auto подбирает кодек для каждого контейнера. Очередь делится на блоки по 20 проектов. После остановки выберите ту же папку с теми же настройками и исходниками. Готовые файлы сверяются с журналом. Прерванный файл кодируется заново. Не перемещайте журнал .multstudio-*.json.

Пределы безопасности включают размер проекта 4 МБ, входной таблицы 4 МиБ и одной временной шкалы до четырёх часов. На слабом ПК используйте экономичный профиль, уменьшенный предпросмотр и короткий контрольный экспорт. Приложение не требует оплаты за снятие ограничений.


### Перенос проекта и списки отрезков

В меню «Файл» выберите «Собрать папку с исходниками». Редактор создаст новую папку. Для переноса скопируйте её целиком, затем откройте Project.json. В папку входят текущий монтаж, варианты, исходные файлы целиком, используемые LUT и контрольные суммы. Настройки компьютера, модели и системные шрифты остаются на старом устройстве. Проверьте права на содержимое перед передачей.

В окне экспорта отметьте загрузку отрезков CSV/TSV. Оставьте ручное поле пустым. Для нескольких вариантов включите «Все варианты». Сохраните таблицу UTF-8 с заголовком. Строки идут в порядке вывода. Пример для двух вариантов монтажа:

~~~csv
source,in,out,variant
media/camera.mp4,00:04.500,00:07,1
@,0,2,2
~~~

Путь к исходнику задаётся относительно папки проекта. Время в первой строке отсчитывается от начала файла на основной дорожке. Отрезок смещается вместе с клипом и учитывает его скорость. Если файл повторяется на одной дорожке или клип обращён, зациклен либо заморожен, используйте знак @ и секунды от начала монтажа, как во второй строке. Номер варианта начинается с единицы. Его можно опустить при единственном совпадении. Проверьте первый и последний кадры. Окно экспорта привязывает границы к сетке кадров. Дубли, неопознанные строки и слишком короткие источники блокируют старт всей партии.

В «Монтаже по тексту» выберите слова или реплики с Ctrl. «Заменить сигналом» подменит итоговый звук, включая фон, в этих интервалах на тон 900 Гц. Текст титров останется видимым. Для возврата используйте Ctrl+Z или «Убрать сигналы». После изменения положения клипа проверьте границы в режиме монтажа. Команда «Переименовать спикера» меняет только подписи вида «Анна:» в начале строк.

## English

### Changes in 4.5

**Two languages in one project.** Under Speech & text, choose Caption tracks. Name both tracks, then activate the other track before importing or editing its text. Editing, voiceover and subtitle file exports use the active track. A rendered video can show either track, both, or neither. Projects with two tracks require 4.5 or later. Keep a separate copy for older editors.

During translation review, keep the original on the spare track if it is free. If a translation stops, retry with the same model and language in the open project. Completed, unchanged lines stay in memory until you switch languages or models, finish or dismiss review, or close the project.

**Quick edits.** Caption at playhead places a new line or moves one with its word marks. ASS uses centiseconds, so some frame boundaries are unavailable at 120 fps. Batch clip settings applies selected properties to a subset of clips with a single undo.

**Interviews.** In Studio, open Interview cut. Enter a time budget in seconds, pin quotes and click Suggest. Review the selection and adjust it before applying. Pairing relies on punctuation. Include whole phrases when either track lacks word boundaries.

**Voice preview.** Connect a trusted local Piper executable and voice with its JSON file. Under Speech & text, open Voice preview, choose the speed and try up to 140 characters. No preview audio is added to the timeline. See [SHA-256 package pins](piper-win311.txt) for a clean Windows x64 CPython 3.11 environment. The installer excludes engines and model weights.

**CPU fallback.** Opt in at export to switch to software H.264 once if hardware initialization fails. There is no automatic replay after output data or encoding progress.

### Changes in 4.4

* **Brush and reveal.** Paint over the first frame of an upper video layer. Right-click to undo a stroke. Zero seconds keeps the canvas matte fixed. A positive duration reveals the layer in stroke order. Split after the reveal ends. Use tracking separately for moving subjects.
* **Word timing.** Enter seconds directly or mark word boundaries with F6 and F7 in the mix preview. F8 toggles playback. Ctrl+Z restores the whole caption. Voice cleanup now compensates for 25 ms of filter delay.
* **Export.** Select CPU, enter mp4,webm and enable concurrent formats. Low memory, limited disk or CPU, Economy and the scene cache use sequential mode. The optional Windows memory cap applies to committed memory after encoder launch. Parallel encoders share a budget. Separate estimates apply to other processes and VRAM. A failure can point to the last known encoder position when the timeline matches. The fault may be elsewhere.
* **Transfer.** Choose Verify collected project and open Project.json to compare the project, variants, media and LUTs against the manifest. This checks file integrity only. To re-render a completed project with updated effects, use a fresh destination.
* **Models and hardware.** Select a model to see exact reference sizes. Shared packages count once. Piper RU includes seven wheels for clean Windows x64 CPython 3.11, excluding Python itself.
* **RIFE.** Select a forward 1× clip and choose Double frame rate. Point to rife-ncnn-vulkan.exe from the [20221029 Windows x64 release](https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029) with vcomp140.dll and rife-v4.6. Approve a local trial, inspect motion boundaries and confirm before saving. Occlusions may produce artifacts. The first audio stream becomes stereo PCM at 48 kHz. A new FFV1 MKV uses the source without effects. Check disk space. Requires Vulkan and NVIDIA memory reporting, upright constant-rate 8-bit SDR input at 1–60 fps up to 1080p and 1800 frames.

For media up to 120 seconds, FFmpeg scdet and metadata can refine detected hard cuts at source timestamps. Longer inputs use two samples per second. Review suggested cuts before exporting.

The editor works locally without registration, a subscription, activation or a forced watermark. Every supported export format and resolution is available free of charge. Install compatible FFmpeg and FFprobe locally. Optional speech, image and language models have their own licensing terms. Check the rights for your weights, voice and media.

Use a UTF-8 CSV or a plain XLSX file with id, name and price columns. Match each ID to its local photo or video. Select both layouts to build portrait and landscape timelines per product.

Select a recording on a lower track and choose **Sync recording**. Review the suggested shift before applying. The first 45 seconds must share audio with the camera, with at most 12 seconds of offset. Periodic audio may be ambiguous. Clock drift is not corrected. The original recording is preserved.

Copy one effect and paste it into a clip or a track. Shift captions and words together in milliseconds. Try “Portrait without cropping” and “Smooth audio cuts”. The latter applies short audio ramps at adjacent cuts.

Separate ranges with semicolons and formats with commas. Auto selects compatible codecs. The queue writes receipts in groups of 20 timelines. After interruption choose the same output folder with unchanged inputs and options. A partly encoded file starts over. Retain the hidden receipt files.

Project JSON is limited to 4 MB, spreadsheets to 4 MiB and a timeline to four hours for technical reasons. On a smaller machine start with the economy profile and a short export.

### Transfer, cut lists and speech

Choose **File → Collect project and media**. Move the entire new folder, then open Project.json. It includes all variants, full referenced originals, LUTs and a hash index. Fonts, models and preferences stay on the original device. Check media rights before sharing.

Choose **Load ranges from CSV/TSV** in Export with the typed ranges left blank. See the UTF-8 example above. Each row specifies one clip on the main track using a project-relative source and original media times, or @ with timeline times. Seconds and HH:MM:SS.s are accepted. Variant numbers start at 1. Enable **All variants** to address other edits. Select @ for repeated, reversed, frozen or looping sources. Ranges snap to frames. Rows determine output order. Incorrect or ambiguous entries stop the batch before encoding.

Ctrl-select transcript lines or timed words, then choose **Bleep selection**. The 900 Hz tone replaces the entire mix, including background, at these timeline times. Captions remain visible. Review boundaries after moving clips. Undo or clear all tones to restore the mix. **Rename speaker** changes leading labels such as Anna: while preserving the dialogue.
