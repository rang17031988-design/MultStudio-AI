# MultStudio AI 2.0 RC 2

**Русский**

Нажмите Ctrl+Alt+M, чтобы выбрать модель для задачи. Сетевые подключения выключены при первом запуске. Каждый запрос подтверждается отдельно. Внешние сервисы могут брать плату. [Инструкция и таблица проверок](CONNECTIONS.md).

В редакторе исправлен первый шаг после перемотки и переход на соседние кадры с переменной частотой. Добавлена проверка размера и длины одного кадра от FFmpeg при создании обложек. Перенос проекта учитывает различие меток времени Windows. Сравнение контрольных сумм медиа сохранено.

Для оценки используйте копии и [ограничения выпуска](../LICENSE_AUDIT.md). Проверка в фоновом режиме не подтверждает работу динамиков или всех дисплеев. Редактор не предоставляет облачных ключей.

**English**

Ctrl+Alt+M opens task routing. HTTP connections start disabled. Every call asks for permission. External providers may charge fees. See [setup and evidence](CONNECTIONS.md).

Frame stepping now anchors the first step after a seek and handles adjacent variable-rate frames. The cover path checks the size and exact length of the decoded RGB frame. Project transfer reconciles Windows path and open-handle times while retaining media digest checks.

Evaluate copies only. Review [distribution limits](../LICENSE_AUDIT.md). Offscreen checks cannot qualify a physical audio output or arbitrary displays. No API credentials are supplied.

[First project / Первый проект](USER_GUIDE.md) · [Local models / Локальные модели](MODELS.md) · [Previous candidate / Предыдущая версия](RC1.md)
