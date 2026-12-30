# MultStudio AI 2.0.0-rc.4 · Source pre-release

**About**

A local Windows video editor with multitrack editing, batch workflows, captions and optional AI connections. No editor account required.

**Описание**

Бесплатный видеоредактор для Windows. Монтаж на нескольких дорожках, субтитры, пакетная сборка и нейросети по выбору. Регистрация в редакторе не требуется.

**Topics**

`video-editor` `video-editing` `timeline` `ffmpeg` `pyside6` `python` `windows` `subtitles` `batch-processing` `offline-first` `local-ai`

## Release notes

Build a short sequence, cut it on the timeline and export an MP4 on your PC. This candidate ships as source with a Windows x64 setup script. See [installation](INSTALL.md) and [known limitations](RC4.md). Computer vision has a separate build recipe. FFmpeg, voices, models and cloud credentials are not bundled. Third-party services may charge for use.

В этой предварительной версии можно собрать короткую сцену, разрезать её на шкале и экспортировать MP4 на своём компьютере. Предлагаются исходники со сценарием установки для Windows x64. См. [инструкцию](INSTALL.md) и [ограничения](RC4.md). Компьютерное зрение собирается отдельно. FFmpeg, голоса, модели и ключи в комплект не входят. Сторонние сервисы могут быть платными.

## Files / Файлы

- **MultStudioAI-Source.zip** — source snapshot from `v2.0.0-rc.4` / исходники из тега.
- **Aurora.mp4** — optional [silent export](ARTWORK.md) / [демонстрация без звука](ARTWORK.md).
- **SHA256SUMS.txt** — SHA-256 for the two files above / контрольные суммы этих двух файлов.

Verify with `Get-FileHash .\MultStudioAI-Source.zip -Algorithm SHA256` before extracting. Automatic archives created by a hosting provider may differ at the byte level. Compare the named attachment. Проверяйте именно прикреплённый архив с указанным именем. Контрольная сумма не заменяет цифровую подпись.

[Distribution review / Условия](../LICENSE_AUDIT.md) · [Contributing / Участие](../CONTRIBUTING.md) · [Security / Безопасность](../SECURITY.md)
