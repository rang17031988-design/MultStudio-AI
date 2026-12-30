# MultStudio AI 2.0 • Alpha 3

**Локальная сборка для проверки.** Сохраните исходники и первую копию проекта отдельно. В окне редактора откройте **Студия → Поиск команд** (Ctrl+K). Ctrl+Shift+P переключает простой и профессиональный режимы. Начните с [установки](INSTALL.md) и [первого монтажа](GUIDE.md).

## Выберите задачу

| Нужный результат | Как получить | Что проверить вручную |
|---|---|---|
| Выбрать эпизод | Выделите видео, нажмите Ctrl+Shift+H. Просмотрите предложенные границы и добавьте фрагмент в конец. | Подробная оценка резкости, света и движения берёт 8 кадров/с за первые 90 секунд исходника. Неподвижный кадр может быть осмысленным. |
| Сократить речь | Введите титры или распознайте речь. Откройте Ctrl+Shift+T. Проверьте текст и выберите фразы. | Проверьте паузы и стыки, сохраните исходный монтаж отдельно. [Речь и субтитры](SPEECH.md) |
| Сделать несколько Shorts | В окне расшифровки выберите Shorts, укажите ограничение в секундах, проверьте заголовки и выделите строки. При экспорте выберите все варианты. | Новый набор заменяет предыдущие варианты. Проверьте кадрирование и читаемость каждой версии. |
| Создать серию роликов по таблице | Откройте «Студия → Каталог роликов», выберите CSV, XLSX либо папку, сверьте файлы, цены и названия. | Подбор по имени файла требует проверки. Для начала выведите одну строку на шкалу. [Примеры каталога, стиля и обложки](CATALOG.md) |
| Перенести фильм | Сохраните JSON и скопируйте всё дерево медиа. При потере связи откройте «Шаблоны → Найти перемещённые файлы». | Сравните предложенные пути с оригиналами. Для одинаковых имён укажите точный файл вручную. |

**Сохранение.** В одном файле проекта помещаются основной монтаж и до 19 дополнительных вариантов. Общий предел JSON составляет 4 000 000 байт. Правки на шкале относятся к основному монтажу. Для больших наборов сохраните версии раздельно. При аварии сперва выберите «Файл → Восстановить». Последние локальные снимки могут смениться при работе над другим проектом.

**Экспорт.** Для точных совпадений на границах кадров редактор может повторно использовать короткую последовательность в памяти. Это зависит от состава дорожек и свободной памяти. После сбоя кодирования посмотрите сообщение об ошибке и выберите другой режим вручную. Сохраните промежуточные квитанции рядом с готовыми файлами. Локальные модели подключаются [отдельно](MODELS.md).

## English quick start

This is a private Windows evaluation build. Use project copies. Press **Ctrl+K** to find commands, **Ctrl+Shift+P** to change workspace and **Ctrl+Shift+H** on a selected source to inspect suggested highlights. Detailed exposure and movement diagnostics sample the first 90 seconds at 8 fps. Inspect suggested edits before appending.

For a spoken clip, import or transcribe captions and use **Ctrl+Shift+T**. In the Shorts pane set a time limit, select complete phrases and confirm the titles. Save before replacing a variant set. **Ctrl+E → All variants** renders the selected cuts. The project saves the primary sequence plus up to 19 extra variants within a 4,000,000-byte limit. Only the primary sequence is editable on the timeline.

For a catalogue, use **Studio → Product videos**. Review the file mapping, apply a local Brand Kit and send a single row to the timeline before exporting a batch. For cover art, select a visual shot and open **Studio → Cover designer**. The frame comes from the source shot. Compare it with the edited result before using it.

**Boundaries.** No automatic upload. The app requires a separate FFmpeg toolchain. Speech, translation and neural workflows depend on compatible, separately licensed local assets. Recognition, reframing and generated media require human review. Keep a backup of the media tree. Unsigned binaries remain under distribution review.
