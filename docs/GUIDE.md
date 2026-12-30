# Первый монтаж • First edit

## За пять минут

1. Для занятия достаточно копии короткого видео. Если есть учебный набор, распакуйте его в отдельную папку и откройте 03-Voice.json. Для своего фильма положите файлы рядом или в подпапки. Создайте проект через Ctrl+N, сохраните его в корне папки. Первый импорт тоже задаёт корень. Импортируйте через Ctrl+I или перетащите файл. Один щелчок по файлу показывает источник, двойной добавляет его на шкалу.
2. Выберите клип. Потяните его вправо или на другую совместимую дорожку. Правый край меняет длину. Щёлкните по линейке и нажмите Ctrl+B для разреза. «Склеить» объединяет соседние непрерывные части одного исходника. Ctrl+D дублирует, Ctrl+Shift+C и Ctrl+Shift+V копируют и вставляют по курсору. Ctrl+Z и Ctrl+Y отменяют и возвращают правку.
3. В панели справа задайте начало исходника и длину в секундах. Нажмите «Применить». Для наложения переместите один клип на V2. В «Движении» задайте масштаб 0,3 и положение X = 0,9, Y = 0,1. Поля со стрелкой задают конечное значение. Вкладка «Холст» задаёт разрешение всего проекта, FPS, титры и автоматическое приглушение музыки.
4. Для склейки с перекрытием надвиньте новый клип на предыдущий, выберите fade и укажите длительность входа, например 0,3 секунды. Исходник в центре не отражает эффекты. Кнопка «Монтаж» рассчитает уменьшенную копию всей шкалы и запустит её со звуком. Пробел переключает паузу, Alt+стрелки делают шаг, двойной щелчок открывает просмотр на весь экран. Esc возвращает окно. Изменения требуют нового расчёта просмотра.
5. Нажмите Ctrl+T для текста. Время в таблице указывается в секундах. Выберите стиль clean, pop или karaoke на холсте. Импорт SRT, VTT и ASS переносит время и обычный текст, а не все стили исходного файла. Для распознавания выберите клип и «Речь и текст» → «Распознать речь». Проверьте границы новых реплик перед заменой предыдущих. Подсветка использует распознанные метки при совпадении слов. При отсутствии точных временных меток слова остаются без подсветки.
6. Нажмите Ctrl+S, затем Ctrl+E. Для пары файлов включите чистую версию. Форматы указываются через запятую. Выберите отдельную выходную папку. После прерывания заново выберите те же материалы и настройки. Очередь пропустит проверенные готовые файлы при наличии квитанции .multstudio-*.json. Остановленный текущий файл пересчитывается целиком. Не переименовывайте квитанцию.

## Автомонтаж

Откройте Ctrl+M и выберите папку без готовых экспортов. Пример команды — «Собери 2 вертикальных видео на 16 секунд в такт музыке». Проверьте числа, режим фото и дорожку до запуска. Анализ использует выборку, резкость и изменения яркости. Нужен запас различающихся планов. Длина может быть меньше запрошенной. Редактируется первый вариант. Сохраните весь набор через Ctrl+S. Для экспорта укажите «Все варианты». Если варианты не помещаются в один проект, разделите их через API. Метка паузы и оценка тряски являются подсказками. Не удаляйте исходники.

## Recovery

The editor writes the current recovery snapshot and keeps a fallback in the local profile. File → Recover tries the fallback if the latest snapshot fails validation. Recover before editing a different project. An explicit save over an existing document keeps one .backup. Keep a separate media backup. Use Templates → Locate missing files to search by unique filename within the project tree, then confirm the proposed paths. For ambiguous matches use Templates → Relink source. Verify duration and trims. The UI undo stack covers up to 80 edits in the current project. Project files reference the media, they do not contain it.

## English quick start

Open 03-Voice.json in the sample folder or save a new project next to your media. Import files, double-click an item, drag clips or resize the right edge, click the ruler and press Ctrl+B to split. Apply inspector changes explicitly. Switch from Source to Sequence to render a cached small preview. Change canvas format, subtitle style and mix settings in Canvas. Ctrl+M proposes an editable automatic plan, for example “Make 2 vertical videos 16s to music”. Ctrl+T opens captions. Export using Ctrl+E. Try mp4,webm together with auto codec. Render to a separate directory and retain job receipts for resuming at file boundaries.

## Ограничения / Limits

* До 250 клипов, 8 видеослоёв и 8 звуковых дорожек. Проект до 4 часов и до 4 MB JSON. Автоанализ ограничен первым часом, оценка движущегося центра 90 секундами. Очень длинные проекты лучше разбить вручную.
* Reverse is memory bounded, animated zoom needs a split before animation. Video preview frame accuracy depends on decoder seek support. 120 fps interpolation can take substantial CPU time. Approximate output size excludes full scratch costs.
* Auto edit and translation depend on source quality. The word “AI” does not mean every action invokes a model. The installed default runs local rules plus FFmpeg. Optional speech engines are selected by the user. Face detection uses the included OpenCV 4.x and Haar data. No automatic download.
* Сохраняйте документы из 1.0 под новым именем. Для обеих ориентаций при миграции создаются основной монтаж и дополнительный горизонтальный вариант. Для точного экспорта старых проектов оставлен прежний командный интерфейс.


## Студия / Studio

Ctrl+K откроет поиск команд. Ctrl+Shift+P переключит режим работы. Ctrl+Shift+H предложит фрагменты выделенного источника. Ctrl+Shift+T откроет окно расшифровки и Shorts. Проверьте точки монтажа до сохранения нового набора вариантов.

[Новые возможности / Alpha 3](ALPHA3.md) · [Речь / Speech](SPEECH.md) · [Каталог / Product videos](CATALOG.md) · [Модели / Models](MODELS.md)

## Положение кадра

Выберите клип и откройте «Инструменты → Ключевые кадры и траектория». Щелчок по графику вставляет точку. Перетаскивайте маркер по времени или задайте секунды и нормированные X и Y с клавиатуры. До 48 точек, крайние закреплены по времени. При заполнении холста меняется положение видимой области по той оси, где исходник шире или выше холста. Удаление точки и сброс траектории применяются после OK. Ctrl+Z отменяет изменение.

## Keyframes

Select a video clip, then Tools → Keyframes and tracking. Click the chart to insert a point, drag to move it, or use time and normalised X/Y controls. The 48-point path moves the fill crop on axes with spare pixels. End times stay fixed. Confirm with OK or undo with Ctrl+Z.

## ComfyUI

Команда «Параметры из ComfyUI» читает локальный JSON в формате API с одним KSampler и прямыми входами EmptyLatentImage и CLIPTextEncode. В мастер попадают только текст, шаги, seed и разрешение. Модель выбирается локально. Граф, обработчики, веса и сервер не запускаются. Идентичность результата ComfyUI не подразумевается.

The ComfyUI preset action reads one basic [API-format example](https://github.com/Comfy-Org/ComfyUI/blob/master/script_examples/basic_api_example.py) graph locally. Only the positive prompt, supported dimensions, seed and steps can prefill the local wizard. There is no graph execution, checkpoint loading from JSON, server or custom-node support.
