# Компоненты Windows x64 / Windows x64 dependencies · 2.0.0rc4

[Сборка / Build](docs/BUILD-RC4.md) · [Поставка / Distribution](docs/DISTRIBUTION.md) · [Уведомления / Notices](THIRD_PARTY_NOTICES.md) · [Проверка / Review](LICENSE_AUDIT.md)

**RU.** Локальный кандидат для Windows x64. Здесь указаны проверенные входные материалы и правила упаковки. Состав готовой поставки сверяйте по распакованным файлам, SBOM, журналу сборки и `notices/inventory.json`. Последний перечисляет материалы пакетов Python и детектор. Для статически включённых частей нужен также анализ компоновки.

**EN.** Local Windows x64 candidate. This register covers inspected inputs and packaging rules. Compare the unpacked files with the matching SBOM, build record and `notices/inventory.json`. The latter covers Python package materials and the detector. Statically linked components also require link records.

## Среда / Environment

| Источник / Source | Русский | English |
|---|---|---|
| [CPython 3.14.11](https://www.python.org/downloads/release/python-31411/) · [Windows](https://github.com/python/cpython/blob/v3.14.11/PCbuild/get_externals.bat) | Интерпретатор x64, стандартная библиотека и выбранные расширения. Сохранить PSF и исторические условия. | x64 interpreter, standard library and selected extensions. Keep PSF and historical terms. |
| [OpenSSL 3.5.10](https://github.com/openssl/openssl/blob/openssl-3.5.10/LICENSE.txt) · [Expat 2.11.0](https://github.com/libexpat/libexpat) | Входные компоненты Python также включают libffi 3.4.4, libbz2 1.0.8, XZ 5.2.5, mpdecimal 4.0.0, zlib-ng 2.2.5 и части HACL*. Состав зависит от выбранных расширений. | Python inputs also include libffi 3.4.4, libbz2 1.0.8, XZ 5.2.5, mpdecimal 4.0.0, zlib-ng 2.2.5 and HACL* code. Inclusion depends on the selected extensions. |
| [PySide6-Essentials](https://pypi.org/project/PySide6-Essentials/6.12.1/) · [Addons](https://pypi.org/project/PySide6-Addons/6.12.1/) · [Shiboken6](https://pypi.org/project/shiboken6/6.12.1/) · [Qt 6.12.1](https://download.qt.io/official_releases/qt/6.12/6.12.1/submodules/) | Все три пакета версии 6.12.1. Основные DLL Qt — Core, Gui, Widgets, Network, Multimedia, MultimediaWidgets и Svg. Системное воспроизведение Windows. В Qt Gui выявлена libpng 1.6.59. | All three packages use 6.12.1. Principal Qt DLLs include Core, Gui, Widgets, Network, Multimedia, MultimediaWidgets and Svg. Native Windows playback. Qt Gui identifies libpng 1.6.59. |
| [NumPy 2.6.0](https://pypi.org/project/numpy/2.6.0/) · [OpenBLAS 0.3.34](https://github.com/OpenMathLib/OpenBLAS/blob/v0.3.34/LICENSE) | В копиях расширений `_multiarray_umath` и `_pocketfft_umath` восстановлено стандартное имя импорта `msvcp140.dll`. Пересчитаны контрольные суммы PE. Протокол с хешами — `notices/NUMPY-RELINK.json`. | Two copied extensions, `_multiarray_umath` and `_pocketfft_umath`, use the standard `msvcp140.dll` import name and recalculated PE checksums. See `notices/NUMPY-RELINK.json` for hashes. |
| [Microsoft Visual C++ x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) | Устанавливается пользователем отдельно. Проверена версия 14.51.36247. Сборщик исключает отдельные файлы VC Runtime, UCRT и API Set. | Installed separately by the user. Version 14.51.36247 was checked. The packer excludes standalone VC runtime, UCRT and API set files. |

## OpenCV 4.14.0

**RU.** Из [исходного архива 4.14.0.94](https://pypi.org/project/opencv-python-headless/4.14.0.94/#files) взята часть `opencv/`. Для Python 3.14 собран отдельный `cv2.pyd` со статической компоновкой. В составе core, imgproc, objdetect, video, dnn, calib3d, features2d, flann и привязки Python. Подключены zlib 1.3.2 и Protocol Buffers 3.19.1. Нет imgcodecs и videoio. PNG, IPP, ITT, FFmpeg и OpenCL отключены. Запись о JasPer в конфигурации не сопровождается соответствующей библиотекой в списке компоновки. XML для лиц поставляется отдельно от расширения.

**EN.** The `opencv/` subtree of the [4.14.0.94 source archive](https://pypi.org/project/opencv-python-headless/4.14.0.94/#files) supplies the custom Python 3.14 extension. The statically linked `cv2.pyd` includes core, imgproc, objdetect, video, dnn, calib3d, features2d, flann, Python bindings, zlib 1.3.2 and Protocol Buffers 3.19.1. The module list excludes imgcodecs and videoio. PNG, IPP, ITT, FFmpeg and OpenCL are disabled. The configuration mentions JasPer, but the inspected link list contains no JasPer library. The face detector XML is separate.

| Файл после подготовки / Prepared file | SHA-256 |
|---|---|
| `cv2.pyd` · после нормализации путей сборки / build paths normalised | `954a9c3236d330feda477f2e439d15aa4648ea8103b9539e963f0ad1ef54627c` |
| `haarcascade_frontalface_default.xml` | `0f7d4527844eb514d4a4948e822da90fbb16a34a0bbbbc6adc6498747a5aafb0` |

## Сборка и внешние инструменты / Build and external tools

**RU.** Для CPython 3.14 x64 используйте `installer-windows-314.lock`, `requirements-windows-314.lock` и `build-windows-314.lock` с проверкой хешей. Отдельно соберите расширение OpenCV по [инструкции](docs/BUILD-RC4.md). Краткий requirements.txt и прежние наборы 311/313 не воспроизводят эту конфигурацию. Использованы CMake 4.5.2, Ninja 1.13.2 и [LLVM-MinGW UCRT x86_64 20261215](https://github.com/mstorsjo/llvm-mingw/releases/tag/20261215). Упаковка — PyInstaller 6.22.3 и hooks-contrib 2026.11. Установщик на C# использует системную .NET Framework и содержит архив Portable.

**EN.** Use the hash-checked `installer-windows-314.lock`, `requirements-windows-314.lock` and `build-windows-314.lock` for CPython 3.14 x64. Build OpenCV separately using the [recipe](docs/BUILD-RC4.md). The short requirements.txt and older 311/313 sets cannot reproduce this configuration. Tools include CMake 4.5.2, Ninja 1.13.2, LLVM-MinGW UCRT x86_64 20261215, PyInstaller 6.22.3 and hooks-contrib 2026.11. The C# installer uses the system .NET Framework and embeds the Portable archive.

[FFmpeg 8+ / FFprobe](https://ffmpeg.org/download.html) · [Установка и внешние кодеки / Installation and external codecs](docs/INSTALL.md) · [Отдельные модели / Optional models](MODEL_LICENSES.md)

## [Protobuf 3.19.6](https://github.com/protocolbuffers/protobuf/releases/tag/v3.19.6) · [CVE-2022-1941](https://github.com/protocolbuffers/protobuf/security/advisories/GHSA-8gq9-2x98-w8hf)

The OpenCV subtree now builds against a trimmed Protobuf 3.19.6 (BSD-3-Clause).
Eight updated files are identified by packaging/protobuf-delta.json. The vendor
text_format.cc retains OpenCV's custom parser. Only two comments changed
in that file upstream. Both Protobuf licence snapshots are identical.
The engine verifies the size and SHA-256 of the exact ONNX buffer used by OpenCV.

В состав OpenCV входит сокращённый Protobuf 3.19.6 под BSD-3-Clause. Заменены
восемь файлов. В text_format.cc сохранены доработки OpenCV. В этом файле
между исходными выпусками Protobuf различаются только два комментария.
Оба текста лицензии совпадают. В декодер ONNX поступают именно те байты,
которые прошли проверку размера и SHA-256.

This branch is historical. Review new advisories before each distribution. / Ветка архивная. Проверяйте новые предупреждения перед выпуском.
