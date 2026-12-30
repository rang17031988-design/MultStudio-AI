# Уведомления о сторонних компонентах / Third-party notices · 2.0.0rc4

[Компоненты / Dependencies](DEPENDENCIES.md) · [Сборка / Build](docs/BUILD-RC4.md) · [Поставка / Distribution](docs/DISTRIBUTION.md) · [Условия выпуска / Release review](LICENSE_AUDIT.md)

**RU.** [MIT](LICENSE) применяется к собственному коду редактора. У каждой сторонней части сохраняются её лицензия, уведомления и отказ от гарантий. В исходниках см. `packaging/licenses` и перечень хешей `index.json`. В Windows сохраните каталог `notices`, тексты лицензий рядом с приложением и сопровождающий архив Qt. Далее приведён указатель. Полные тексты определяют права на соответствующие файлы.

**EN.** [MIT](LICENSE) covers the editor's own code. Each third-party component retains its licence, notices and disclaimers. The source tree includes `packaging/licenses` with its hash index `index.json`. Keep the Windows `notices` directory, licence texts beside the executable and the accompanying Qt archive. This is a guide to those materials. The full terms govern each file.

## Qt · PySide6 · Shiboken6 · 6.12.1

Copyright © The Qt Company Ltd and other contributors. [LGPLv3](https://www.gnu.org/licenses/lgpl-3.0.html) · [GPLv3](https://www.gnu.org/licenses/gpl-3.0.html) · [Qt obligations](https://www.qt.io/development/open-source-lgpl-obligations)

**RU.** Для допускающих это библиотек используется LGPLv3. Разрешены их изменение, замена совместимыми версиями и обратная разработка объединённой программы для отладки этих изменений. Закройте приложение. Работайте с отдельной копией Portable. В `_internal/PySide6` и `_internal/shiboken6` сохраните структуру, имена, архитектуру x64 и совместимость интерфейсов. Меняйте согласованный набор библиотек, привязок, модулей Python и подключаемых компонентов. Сохраните исходный комплект для отката. Системные файлы Windows оставьте без изменений.

**EN.** Eligible libraries use LGPLv3. You may modify them, substitute interface-compatible builds and reverse engineer the combined work to debug those changes. Close the app and use a separate writable Portable copy. Preserve the layout, names, x64 architecture and ABI in `_internal/PySide6` and `_internal/shiboken6`. Replace a compatible set of libraries, bindings, Python modules and plugins. Keep the original set for rollback. Leave Windows system files intact.

| Материалы / Materials | Назначение / Purpose |
|---|---|
| `MultStudioAI-Qt-6.12.1-Sources.zip` | Отдельный архив рядом с соответствующими пакетами Windows. Внутри README и SHA256SUMS.txt. / Separate companion to the matching Windows packages, with README and SHA256SUMS.txt. |
| `LGPL-3.0-only.txt`, `GPL-3.0-only.txt`, `notices/Qt-LGPL-REPLACEMENT.txt` | Полные условия и инструкция по замене. / Complete terms and replacement instructions. |
| `Qt-6.12.1-attributions.txt`, `Qt-6.12.1-additional-terms.txt` | В каталоге notices. Сторонние части Qt, включая графические библиотеки, шрифтовые движки и данные. / In notices. Qt third-party materials including graphics libraries, font engines and data. |
| `Qt-Public-Suffix-List-MPL-2.0-source.txt` | Исходные данные Public Suffix List под [MPL 2.0](https://www.mozilla.org/MPL/2.0/). / Public Suffix List source data under MPL 2.0. |

## Windows

| Компонент / Component | Русский | English |
|---|---|---|
| [Python](https://docs.python.org/3.14/license.html) | Сохраните `Python-LICENSE.txt` с PSF и предшествующими условиями, файлы CPython, HACL*, Expat, libffi, mpdecimal, XZ и zlib-ng в notices. | Retain `Python-LICENSE.txt` with PSF and historical terms, plus CPython, HACL*, Expat, libffi, mpdecimal, XZ and zlib-ng files in notices. |
| [OpenSSL](https://github.com/openssl/openssl/blob/openssl-3.5.10/LICENSE.txt) | Сохраните уведомление и текст Apache-2.0 из `OpenSSL-3.5.10-*`. | Preserve the copyright and Apache-2.0 files in `OpenSSL-3.5.10-*`. |
| [NumPy](https://numpy.org/doc/stable/license.html) | © 2005–2026 NumPy Developers. BSD-3-Clause и отдельные условия, в том числе OpenBLAS, LAPACK и библиотек GCC с исключением. Сохраните полные и дополнительные тексты NumPy, `NUMPY-MODIFICATION.txt` и `NUMPY-RELINK.json`. | © 2005–2026 NumPy Developers. BSD-3-Clause and separate terms including OpenBLAS, LAPACK and GCC runtime libraries with exception. Keep complete and additional NumPy notices, `NUMPY-MODIFICATION.txt` and `NUMPY-RELINK.json`. |
| [OpenCV](https://opencv.org/license/) | Apache-2.0 для OpenCV, MIT для файлов упаковки sdist. Пути сборки в расширении нормализованы. Сохраните `OpenCV-*`, включая авторство, условия модулей, zlib, Protobuf и SoftFloat. | Apache-2.0 for OpenCV, MIT for sdist packaging. Build paths in the extension were normalised. Retain `OpenCV-*` including copyrights, module terms, zlib, Protobuf and SoftFloat. |
| [Haar XML](https://github.com/opencv/opencv/blob/4.14.0/data/haarcascades/haarcascade_frontalface_default.xml) | Детектор Rainer Lienhart, © 2000 Intel Corporation. Сохраните заголовок XML и `OpenCV-Haar-frontalface-notice.txt`. У детектора собственное разрешение Intel. | Detector by Rainer Lienhart, © 2000 Intel Corporation. Preserve the XML header and `OpenCV-Haar-frontalface-notice.txt`. This detector has its own Intel terms. |
| [LLVM](https://llvm.org/LICENSE.txt) · [MinGW-w64](https://www.mingw-w64.org/) | Сохраните `LLVM-*` и `COPYING.*` для сред выполнения, включая исключения LLVM, libc++, compiler-rt, libc++abi, libunwind и winpthreads по применимости. | Retain `LLVM-*` and `COPYING.*` for the runtimes, including LLVM exceptions, libc++, compiler-rt, libc++abi, libunwind and winpthreads as applicable. |
| [PyInstaller](https://pyinstaller.org/en/stable/license.html) | GPL с исключением для загрузчика и Apache-2.0 для отдельных файлов. См. `PyInstaller-COPYING.txt`. | GPL with the bootloader exception and Apache-2.0 for selected files. See `PyInstaller-COPYING.txt`. |

### Microsoft

**RU.** При первом обычном запуске собранного Windows-приложения показываются только условия для объектного кода Microsoft, в том числе встроенного в CPython. Прочитайте `notices/MICROSOFT-RIGHTS.txt`. При отказе редактор закроется. После принятия в профиле сохраняется хеш текста. Диалог не применяется к запуску исходников. Права на самостоятельные компоненты MIT, PSF и LGPL сохраняются. [Среда Visual C++ x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) устанавливается отдельно.

**EN.** The first ordinary launch of the frozen Windows app asks for agreement only to terms for Microsoft object code, including code linked into CPython. Read `notices/MICROSOFT-RIGHTS.txt`. Declining exits the editor. Acceptance stores a digest of the text in the local profile. Source runs do not show this dialog. Rights in independent MIT, PSF and LGPL components remain intact. Install the Visual C++ x64 runtime separately.

[Условия Microsoft / Microsoft terms](https://visualstudio.microsoft.com/license-terms/) · [Распространение / Redistribution](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files)

## Внешние компоненты / External components

**RU.** FFmpeg, FFprobe, драйверы, системные шрифты, модели, голоса и сетевые службы подключаются отдельно. Сверяйте права конкретной версии и материалов перед использованием и дальнейшей передачей.

**EN.** FFmpeg, FFprobe, drivers, system fonts, models, voices and online services are separate. Check the exact terms for your versions and materials before use or redistribution.

[FFmpeg](https://ffmpeg.org/legal.html) · [Модели / Models](MODEL_LICENSES.md) · [Материалы / Assets](COPYRIGHT.md)

## Qt translations / Переводы Qt

Qt, Qt Help, Qt Base and Qt Multimedia translation catalogs use BSD-3-Clause. See Qt-6.12.1-translations-BSD-3-Clause.txt in the licence collection. Каталоги переводов Qt, Qt Help, Qt Base и Qt Multimedia распространяются по BSD-3-Clause. Сохраните полный текст из указанного файла вместе с переводами.
