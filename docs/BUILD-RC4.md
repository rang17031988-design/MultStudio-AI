# Build RC 4 on Windows x64 / Сборка RC 4

Use a **new, short, ASCII-only absolute directory** at least 20 characters long, separate from the checkout. Allow at least 7 GiB plus room for test output. Work on a private local volume. Use ordinary user permissions. Reproduces the process and version pins. Resource timestamps, toolchain paths, ZIP metadata and signatures may change binary hashes.

Используйте **новый локальный каталог** с коротким латинским путём длиной от 20 символов. Оставьте 7 ГиБ и запас для тестов. Команды запускаются из корня проекта без прав администратора. Поддерживается повторение процесса с фиксированными входными файлами. Метаданные компилятора, пути и даты в ZIP могут менять итоговые хеши.

## 1. Inputs / Источники

Use a trusted Python 3.11+ to bootstrap, FFmpeg and FFprobe 8+ on PATH, Microsoft x64 VC runtime, Windows Media Foundation and .NET Framework 4 x64 csc.exe. Get the six originals from [vendors.json](../packaging/vendors.json) by the exact filenames into `$w\private\sources`. The table contains name, official URL and SHA-256. Do not execute downloads before verification. Also save [the official v3.19.6 archive](https://codeload.github.com/protocolbuffers/protobuf/tar.gz/refs/tags/v3.19.6) as `protobuf-v3.19.6.tar.gz` in the same folder. SHA-256 `9a301cf94a8ddcb380b901e7aac852780b826595075577bb967004050c835056`. Use source files from a trusted checkout. The installer wheel lock, runtime lock and build lock identify the remaining PyPI inputs.

Скачайте шесть файлов из таблицы и седьмой архив Protobuf по ссылке выше с указанными именами. Требуются 64-разрядные Windows, Visual C++ Runtime, медиа-компоненты Windows, компилятор csc.exe из .NET Framework 4 и FFmpeg с FFprobe. Проверяйте коды выхода на каждом шаге. Для автономной сборки подготовьте колёса из трёх файлов .lock и используйте параметры pip `--no-index --find-links`. Не используйте флаг Python -O.

```powershell
$w = 'D:\Build\MultStudio-RC4'
New-Item -ItemType Directory -Force "$w\temp" | Out-Null
$env:TEMP=$env:TMP=$env:TMPDIR="$w\temp"
$env:PYTHONPATH=''
$env:PYTHONNOUSERSITE='1'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PIP_CACHE_DIR="$w\pip"
python -I -B packaging\prepare.py $w
python -I -B packaging\upgrade_protobuf.py $w
$rt="$w\private\runtime"
& "$rt\base\python.exe" -I -B -m venv --without-pip "$rt\venv"
$py="$rt\venv\Scripts\python.exe"
python -I -m pip --python $py --isolated install --only-binary=:all: --require-hashes -r installer-windows-314.lock
& $py -I -m pip --isolated install --only-binary=:all: --require-hashes -r requirements-windows-314.lock -r build-windows-314.lock
& $py -I -m pip check
& $py -I -B packaging\cvbuild.py $w configure
& $py -I -B packaging\cvbuild.py $w build 2
& $py -I -B packaging\install_cv.py $w
```

Preparation checks and extracts the inputs, adding the marked iterator includes to two C++ source files. The default OpenCV wheel is **not** installed. The OpenCV core, image processing, object detection, video tracking and DNN components link into a single Python extension. No OpenCV image decoders, IPP or FFmpeg plugin. Build results and fingerprints go to `qa`. Use a matching architecture when replacing dependencies. Update the inventory and licence review whenever the build changes.

Вместо готового колеса OpenCV собирается модуль из исходников с двумя явно отмеченными включениями заголовка iterator. Модуль читает массивы пикселей. В нём нет декодеров изображений, IPP и плагина FFmpeg. В каталоге qa находятся протокол и отпечатки сборки. После изменения компонентов пересмотрите ведомость и лицензии.

## Run with computer vision from source / Запуск из исходников с компьютерным зрением

After a successful build, run the following command at the root of this checkout. No packaged release is needed. For the basic editor see [Install](INSTALL.md). After testing, open a fresh shell before starting a normal session.

После сборки расширения выполните команду в корне исходников. Установщик и Portable не требуются. Для основного монтажа достаточно [простой установки](INSTALL.md). Для обычной работы после испытаний откройте новую консоль.

~~~powershell
& "$w\private\runtime\venv\Scripts\python.exe" -s -B -m multstudio gui
~~~

## 2. Verify and package / Проверка и упаковка

```powershell
$env:PATH="$rt\venv\Scripts;$env:PATH"
$env:MS_HOME="$w\test-profile"
$env:QT_QPA_PLATFORM='offscreen'
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='2'
$env:MS_NUMPY_WHEEL="$w\private\sources\numpy-2.6.0-cp314-cp314-win_amd64.whl"
& $py -s -B -m unittest discover -s tests -v
& $py -B tooling\check_docs.py
.\packaging\freeze.ps1 -Destination "$w\dist" -Working "$w\temp"
& $py -B packaging\bundle.py "$w\dist\MultStudioAI" "$w\release"
& "$w\release\Portable\MultStudioAI\MultStudioAI.exe" --self-check --check-preview
Get-FileHash "$w\release\MultStudioAI-Setup.exe","$w\release\MultStudioAI-Portable.zip" -Algorithm SHA256
```

Check every exit code and investigate skips. The packer checks the original and modified hashes for the two unsigned NumPy extensions. It requires the three SPDX texts LGPL-2.1-only.txt, LGPL-3.0-only.txt and GPL-3.0-only.txt from SPDX licence-list-data v3.25.0 in TEMP, or retrieves and verifies the missing texts during packaging. Keep the source archive, SBOM, notices, verification logs and [corresponding Qt sources](DISTRIBUTION.md) separate. Run the application in a new shell without test overrides.

Проверьте каждый код возврата и причину пропусков. Изменения двух расширений NumPy проверяются по хешам до и после. Для сборки без сети подготовьте три текста SPDX v3.25.0 в TEMP. Сборщик сверяет суммы. При обычном запуске используйте новое окно терминала без переменных тестового режима. Автоматическая сборка не подтверждает права на распространение.
