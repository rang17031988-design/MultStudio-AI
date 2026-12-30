# MultStudio AI 2.0 RC 4 · Windows x64

[First project / Первый проект](USER_GUIDE.md) · [FAQ](FAQ.md) · [Full build / Сборка](BUILD-RC4.md)

## Source installation

1. Use a new writable local folder and at least 2 GiB free before installation. Keep your media and saved projects outside the application. Review [dependencies](../DEPENDENCIES.md) before installing.
2. Install [CPython 3.14 x64](https://www.python.org/downloads/windows/) with pip and venv, a compatible [Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170), Media Foundation, [FFmpeg and FFprobe](https://ffmpeg.org/download.html) 8+ on PATH. Use a trusted build with file-based option loading, libass, libx264 and AAC.
3. Extract the entire source archive. Open **Install.cmd** in its root. Only confirm the PyPI download after reviewing the prompt. The installer checks four locked wheel hashes and creates a project-local .venv. For a disconnected PC, use the alternative below with your own trusted wheel directory.
4. Open **Start.cmd**. Check language and preview, import a test clip with Ctrl+I, double-click it and export a copy with Ctrl+E. If setup fails, read the first error in a terminal and use a fresh folder. Existing environments are preserved.
5. The core editor runs without OpenCV. Follow [the native recipe](BUILD-RC4.md) for vision tools. No independent binary download of MultStudio is required. Leave optional network features off for local editing. To remove an isolated source install, close the editor, back up your work and remove only that checkout and its .venv. Settings may persist.

## Установка из исходников

1. Подготовьте пустую папку с правом записи и минимум 2 ГиБ свободного места. Держите свои проекты и материалы отдельно. Изучите [список зависимостей](../DEPENDENCIES.md).
2. Установите CPython 3.14 x64 с pip и venv, Visual C++ x64 и компоненты Media Foundation. Добавьте FFmpeg и FFprobe версии 8 или новее в PATH. Нужна поддержка чтения параметров из файла, libass, libx264 и AAC. Ссылки на разработчиков приведены выше.
3. Распакуйте весь архив и запустите **Install.cmd** из корня. Загрузку четырёх пакетов с PyPI подтверждайте после ознакомления с запросом. Установщик сверит хеши и создаст локальное окружение .venv. Команда для установки из локальной папки без интернета приведена ниже.
4. Откройте **Start.cmd**. Проверьте язык и просмотр. Нажмите Ctrl+I, добавьте тестовый клип двойным щелчком и экспортируйте копию через Ctrl+E. При сбое прочитайте первую ошибку в консоли и повторите установку в новой папке. Уже созданное окружение сохраняется.
5. Базовый монтаж работает без OpenCV. Инструменты компьютерного зрения требуют [отдельной сборки](BUILD-RC4.md). Готовая программа MultStudio не нужна. Для автономной работы оставьте подключения выключенными. При удалении закройте редактор, сохраните свою работу и уберите только эту папку с окружением. Настройки могут сохраниться.

### Offline alternative / Вариант без сети

Use the four exact files matching [the lock](../requirements-windows-314.lock). Пример для локального каталога с четырьмя проверенными пакетами.

~~~powershell
.\Install.cmd --offline "D:\Wheels"
.\Start.cmd
~~~

## For local Windows builds only / Только для собственных сборок Windows

The source download contains no Setup or Portable. Следующие сведения относятся только к отдельно собранной программе.

**Русский.** Запустите MultStudioAI-Setup.exe, выберите родительскую папку и при желании ярлык. Для установки нужна новая подпапка MultStudioAI-2-RC4. Предыдущую установку оставьте отдельно. Без установки распакуйте весь Portable ZIP и откройте MultStudioAI.exe двойным щелчком. Внутреннюю папку _internal оставьте рядом. Окно первого запуска проверит наличие FFmpeg и FFprobe, пробный кодировщик H.264, язык и тему. Для экспорта нужна отдельная актуальная сборка версии 8 или новее [FFmpeg](https://ffmpeg.org/download.html) с FFprobe, поддержкой -/filter_complex, libass, libx264 и AAC в PATH. Достаточно поставить через менеджер программ Windows и перезапустить редактор. Сборка не подписана. Не обходите предупреждения политики компьютера. Сохраните проекты за пределами приложения. Для удаления закройте редактор, запустите Uninstall.exe. В Portable тоже есть Uninstall.exe. Изменённые и посторонние файлы, настройки и проекты останутся. Настройки и снимки восстановления находятся в AppLocalDataLocation MultStudio AI. Переносится программа, профиль остаётся на компьютере.

**English.** Windows x64 release candidate. Launch Setup, choose the parent of a new directory and optionally create a shortcut. Alternatively extract the full Portable zip, including _internal, then double-click MultStudioAI.exe. Both builds require a separate recent FFmpeg and FFprobe on PATH for media processing. Use an FFmpeg 8+ build with file-based option loading, libass, libx264 and AAC. Launch Uninstall.exe while the editor is closed. Modified or unknown files and your settings remain. Keep projects outside the app directory. Follow local code-signing policies. The release candidate is unsigned.


**Runtime / Среда.** Install a current [Microsoft Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) and the standard Windows Media Foundation components. On first interactive launch, review the Microsoft-specific terms for code incorporated in CPython. Declining exits without recording consent. Confirming stores the notice digest locally. No Python installation is needed for Setup or Portable.


[User guide / Руководство](USER_GUIDE.md) · [Models / Модели](MODELS.md) · [Connections / Подключения](CONNECTIONS.md)
