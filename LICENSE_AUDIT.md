# Проверка выпуска / Distribution review · 2.0.0rc4

**Кандидат для выпуска исходного кода. Готовые программы не входят в него.** Это проверка конкретной конфигурации, без гарантии правовой безопасности. Установщик, Portable, исходники и демонстрации требуют отдельных решений.

**Source release candidate. Prebuilt applications are outside its scope.** The review covers this configuration and gives no legal guarantee. Assess Setup, Portable, source and demonstrations separately.

[Поставка / Distribution](docs/DISTRIBUTION.md) · [Сборка / Build](docs/BUILD-RC4.md) · [Компоненты / Components](DEPENDENCIES.md) · [Уведомления / Notices](THIRD_PARTY_NOTICES.md)

## Изменения / Changes

| Область / Area | Русский | English |
|---|---|---|
| [libpng advisory](https://github.com/pnggroup/libpng/security/advisories/GHSA-qvg3-h654-xq3j) | Готовый wheel OpenCV из RC2 включал libpng 1.6.57. С RC3 используется новый модуль без PNG и imgcodecs. Проверены флаги, список модулей, компоновка и импорты PE. У Qt Gui отдельная libpng 1.6.59. Сверьте хеш нового cv2.pyd и наличие других копий в конечном пакете. | The RC2 OpenCV wheel included libpng 1.6.57. The custom extension used since RC3 omits PNG and imgcodecs. Checks covered flags, modules, link inputs and PE imports. Qt Gui has a separate libpng 1.6.59. Check the final cv2.pyd digest and look for additional copies in each package. |
| Intel | IPP отключён. В проверенной компоновке нет IPP и IW. Уведомление Intel в XML относится к самостоятельному детектору лиц. При замене расширения нужно пересмотреть состав и права. | IPP is disabled. IPP and IW are absent from the inspected link inputs. The Intel notice in the XML covers the independent face detector. Review components and rights again if replacing the extension. |
| Microsoft | Две копии расширений NumPy используют стандартное имя системной библиотеки. Отдельные DLL Visual C++ отфильтровываются. У кода Microsoft внутри Windows-сборки Python сохраняются отдельные условия. Диалог при первом запуске относится только к этому коду. Проверить правовое основание передачи пользователям и последующим распространителям. | Two copied NumPy extensions use the standard system library name. Separate Visual C++ DLLs are filtered out. Microsoft code in Windows Python binaries retains separate terms. The first-launch dialog covers only Microsoft code. Check the basis for delivery to end users and downstream distributors. |
| Qt | Подготовлен отдельный архив с исходными материалами, лицензиями и инструкциями по замене. Совместимые библиотеки можно изменять и заменять. Проверить соответствие архива фактически передаваемым модулям, включая Python, плагины, переводы и данные. | A separate archive provides source materials, licences and replacement instructions. Compatible libraries may be modified and replaced. Check coverage against the actual modules, including Python files, plugins, translations and data. |

### MultStudioAI-Qt-6.12.1-Sources.zip

SHA-256 · `83bc9e0da2400eb012815a919c1c32e5b232dc1e3892cd0564e28ab7704536a3`

**RU.** Для выбранной поставки разместите этот архив рядом с соответствующими Windows-пакетами с равным доступом без доплаты. Проверьте рецепты сборки и фактическую возможность запуска с совместимым заменённым комплектом. Сохраняйте права на отладку изменений. Хеш относится к подготовленному архиву. Публичная доступность и полнота соответствующих исходников требуют самостоятельной проверки.

**EN.** For this delivery method, offer this archive alongside the matching Windows packages with equivalent access at no extra charge. Check the build instructions and the ability to run a compatible replacement set. Preserve the right to debug modifications. The digest identifies the prepared archive. Public availability and completeness of corresponding source require separate verification.

[Qt LGPL](https://www.qt.io/development/open-source-lgpl-obligations) · [LGPLv3 §4](https://www.gnu.org/licenses/lgpl-3.0.html#section4) · [GPLv3 §6](https://www.gnu.org/licenses/gpl-3.0.html#section6) · [Microsoft](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files)

## Перед распространением / Before distribution

| Объект / Item | Русский | English |
|---|---|---|
| Git и ZIP / Git and source ZIP | Сохранить MIT, NOTICE и применимые сторонние тексты. Проверить права на имя, графику, примеры и все передаваемые файлы. Проверить историю Git отдельно от архива, исключить секреты и личные данные. | Retain MIT, NOTICE and applicable third-party texts. Check naming, graphics, examples and every supplied file. Inspect Git history separately from the archive and exclude credentials and personal information. |
| Portable | Сверить конечные DLL, PYD, встроенные модули, статические компоненты, SBOM, уведомления и версии с предупреждениями об уязвимостях. Проверить исключение сторонних FFmpeg, Mesa, VC Runtime и случайных импортов. Проверить замену Qt и запуск с внешней средой Microsoft. | Reconcile final DLLs, PYDs, embedded modules, static components, SBOM, notices and versions with advisories. Check exclusion of bundled FFmpeg, Mesa, VC runtime files and incidental imports. Test Qt replacement and startup with the external Microsoft runtime. |
| Setup | Сопоставить вложенный архив с проверенным Portable. Проверить установку, запуск, отказ и принятие условий Microsoft, повторную установку и удаление с сохранением данных. | Match the payload to the reviewed Portable archive. Check installation, startup, decline and acceptance of Microsoft terms, reinstallation and removal with data preservation. |
| Демонстрации / Demos | Проверить источники, согласия на изображение и голос, музыку, шрифты, модели, видимые данные и метаданные каждого материала. | Review provenance, image and voice consent, music, fonts, model terms, visible data and metadata for each asset. |

**RU.** Внешняя установка FFmpeg не определяет права на конкретные кодеки, патенты или материалы. Оцените сборку, способ использования и страны распространения. После любых изменений повторите затронутые проверки на окончательных файлах.

**EN.** Installing FFmpeg separately does not settle codec, patent or content rights. Consider the actual build, use and distribution territories. After changes, repeat affected checks on the final files.

[FFmpeg](https://ffmpeg.org/legal.html) · [Лицензии моделей / Models](MODEL_LICENSES.md) · [Безопасность / Security](SECURITY.md) · [Процедура / Procedure](docs/RELEASE.md)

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
