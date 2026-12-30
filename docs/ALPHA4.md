# MultStudio AI 2.0 • Alpha 4

## Один монтаж, несколько файлов

Выберите «Экспорт». Введите отрезки в секундах, например `0-5; 9,5-12`, и выберите размер `1280x720 + 720x1280`. Пустое поле оставляет весь монтаж. Сначала идёт вариант проекта, затем указанный отрезок, затем размер. Для двух отрезков в одном варианте получатся четыре видео. Для аудио выберите один размер. Лимит партии составляет 20 сочетаний до выбора контейнеров и копий без титров.

Проверьте кадрирование и читаемость титров в обоих размерах. Это применение настроек шкалы к другому холсту. Умное сопровождение настраивается отдельно. Отрезки округляются до кадров. Если обрезка затрагивает сложный эффект или часть фразы без меток слов, расширьте отрезок либо сначала разделите материал вручную.

При повторной выгрузке с теми же данными в ту же папку редактор проверит журнал, содержимое и свойства файлов. Не правьте журнал вручную. Если другая копия программы сохраняет тот же проект, либо файл изменился с момента открытия, сохраните правки под другим именем. Команда «Восстановить» позволяет выбрать сеанс по времени. Старая копия до обновления доступна отдельно.

## Субтитры

Импортируйте SRT или VTT, затем выберите «Привязать слова по JSON». Поддерживаются JSON Whisper с segments[].words[] и полями start, end, word в секундах или tokens из троек [начало, конец, слово]. Нужен тот же текст в том же порядке. Различия регистра и пунктуации допустимы. При несовпадении редактор сохранит прежнюю версию. Проверьте начало фраз и паузы на слух. Отмена доступна после подтверждения. Точность определяется исходными метками.

## Export and recover

Choose Export and enter second ranges such as `0-5; 9.5-12`, or leave the field blank for the whole edit. Paired frame sizes yield landscape then portrait for each range in each variant. Keep the product of those three counts at or below 20. Use a single canvas for audio-only output. Check framing and caption size. Some effect boundaries and unaligned partial phrases require manual cuts.

Use the same output directory to resume a batch. For conflicting edits, use Save As. Recover lists independent sessions by time. Import captions before choosing Align words from JSON. Use measured Whisper segments[].words[] with start, end and word, or tokens containing [start, end, word] triples. Text must match. Review the supplied timing by ear and undo if needed.

This private evaluation build requires FFmpeg and FFprobe on PATH. Optional models are separate. No registration or online editor service is required for these steps.
