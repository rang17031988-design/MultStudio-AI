# First project / Первый проект

[Install / Установка](INSTALL.md) · [Requirements / Требования](FAQ.md) · [Editing reference / Справочник](GUIDE.md) · [RC4](RC4.md)

## 1. Cut and export a clip / Разрезать и выгрузить видео

Use a new local folder and a copy of one short SDR clip. Put inputs in this folder or its subfolders. The first imported file determines the base folder for a new project. Keep the editor’s installation separate from your work.

Создайте локальную папку и положите в неё копию короткого SDR-видео. Остальные материалы разместите рядом или во вложенных папках. Первый импортированный файл определяет базовую папку нового проекта. Храните её отдельно от программы.

| Step | English | Русский |
|---|---|---|
| 1 | Launch the editor. To change the language, use **View → English / Русский** and restart. **Ctrl+Shift+P** switches Simple and Advanced. | Запустите редактор. Для смены языка выберите **Вид → English / Русский** и перезапустите программу. **Ctrl+Shift+P** переключает простой и расширенный режимы. |
| 2 | Press **Ctrl+I** and select the clip. Double-click the imported item to add it to the timeline. | Нажмите **Ctrl+I** и выберите клип. Дважды щёлкните по нему в медиатеке, чтобы добавить на шкалу. |
| 3 | Select the clip, click the ruler near the middle and press **Ctrl+B**. Check both parts. **Ctrl+Z** undoes a change and **Ctrl+Y** redoes it. | Выделите клип, щёлкните по линейке примерно посередине и нажмите **Ctrl+B**. Проверьте обе части. **Ctrl+Z** отменяет правку, **Ctrl+Y** повторяет. |
| 4 | Adjust a clip setting, click **Apply**, then **Sequence**. Wait for the preview to render. Use **Space** for play or pause and **Alt+Left / Alt+Right** for a single frame. | Измените параметр клипа, нажмите **«Применить»**, затем **«Монтаж»**. Дождитесь расчёта предпросмотра. **Пробел** запускает или останавливает воспроизведение, **Alt+← / Alt+→** меняют кадр. |
| 5 | Press **Ctrl+S** and save the JSON project in its base folder. **Ctrl+O** reopens it. This file references the original media. | Нажмите **Ctrl+S** и сохраните JSON-проект в базовой папке. **Ctrl+O** открывает его снова. Файл содержит ссылки на исходные материалы. |
| 6 | Press **Ctrl+E** and choose a new MP4 name. For a first check, try H.264 on CPU if available. Play the export in a separate viewer. Check the cut, the final frames and audio sync. | Нажмите **Ctrl+E** и задайте новое имя MP4. Для первой пробы выберите H.264 на процессоре, если кодек доступен. Откройте готовое видео отдельно, проверьте стык, последние кадры и синхронизацию звука. |

## 2. Create a storyboard / Собрать раскадровку

**EN.** Save the existing edit first. Put two images named for their subjects in a new project folder. Open **Studio → Script to video**. Enter “Sunlight reaches the river. A car crosses the bridge.” Select the files and match each image to a line. Choose portrait or landscape. Leave narration off or select a connected voice. Building replaces the timeline. Review captions and timing before saving. Undo restores the previous edit and leaves generated files on disk.

**RU.** Сначала сохраните текущий монтаж. Поместите в новую папку проекта два изображения, например «Река» и «Мост». Откройте **Студия → Видео по сценарию**. Введите «Над рекой встаёт солнце. Машина пересекает мост». Выберите файлы и сопоставьте каждый кадр с репликой. Укажите ориентацию. Оставьте озвучку выключенной или выберите подключённый голос. Команда «Собрать» заменяет монтаж. Сверьте титры и длительность до сохранения. Отмена вернёт предыдущий монтаж, созданные файлы останутся на диске.

## 3. Other workflows / Другие задачи

* **Ctrl+M** opens auto edit. Save the variants before making a new cut. **Studio → Product videos** accepts CSV or XLSX. In the [catalogue](CATALOG.md), verify the item ID, file, price and framing on one row before exporting a series.
* **Ctrl+M** открывает автомонтаж. Сохраните варианты до следующей сборки. **Студия → Каталог роликов** принимает CSV или XLSX. В [каталоге](CATALOG.md) проверьте артикул, файл, цену и кадрирование на одной позиции перед экспортом серии.
* **Ctrl+Shift+T** opens [transcript tools](SPEECH.md). Verify words, sentence boundaries and the selected range against the recording. Keep separate background audio if the old voice should be removed. Timed dubbing leaves lip movement unchanged.
* **Ctrl+Shift+T** открывает [работу с расшифровкой](SPEECH.md). Сверьте слова, границы предложений и выбранный отрывок с записью. Если исходную речь нужно убрать, используйте отдельную фоновую дорожку. Дубляж по времени не меняет движение губ.

## 4. Models and data / Модели и данные

**EN.** **Ctrl+K** finds commands. **Ctrl+J** opens the edit assistant. Review proposals before applying them. Under **Speech & text → Install or remove model copies**, select trusted matching files. Install engines separately. To remove an unchanged managed copy, disconnect it and reopen the dialog. **Ctrl+Alt+M** opens [connections](CONNECTIONS.md). Leave both permissions off for local editing. Check the complete text, destination and possible cost before confirming any request.

**RU.** **Ctrl+K** ищет команды. **Ctrl+J** открывает помощника монтажа. Проверяйте предложения до применения. В разделе **Речь и текст → Установить или убрать копии моделей** выберите проверенные файлы. Движок устанавливается отдельно. Для удаления неизменённой управляемой копии отключите её и снова откройте диалог. **Ctrl+Alt+M** открывает [подключения](CONNECTIONS.md). Для обычного монтажа оставьте оба разрешения выключенными. Проверяйте полный текст, адрес и возможную плату до подтверждения запроса.

## 5. Move or recover a project / Перенос и восстановление

**EN.** Save first. Use **File → Collect project and media**, then **Verify collected project**. Open the copy before moving the originals. After an interruption, try **File → Recover**. If an earlier `.backup` exists, preserve both versions and open a separate copy with a `.json` extension from the project folder. Save a recovered edit under a new name. Never include your application profile or credentials when sharing media.

**RU.** Сохраните проект. Выберите **Файл → Собрать папку с исходниками**, затем **Проверить копию проекта**. Откройте копию до перемещения оригиналов. После прерывания попробуйте **Файл → Восстановить**. Если есть предыдущий файл `.backup`, сохраните обе версии и откройте отдельную копию с расширением `.json` из папки проекта. Сохраните восстановленный вариант под новым именем. Не передавайте вместе с медиа профиль приложения и ключи.

[Model files / Файлы моделей](MODELS.md) · [Editing tools / Монтаж](FREE.md) · [Privacy / Данные](../PRIVACY.md)
