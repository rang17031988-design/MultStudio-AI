# Changes / Изменения

## 2.0.0rc4 · Source release candidate / Исходный код

- Install the core editor from the checkout with four hash-locked dependencies. No prior Windows package is needed. The vision extension has a separate build recipe.
- Handle a failed worker start, recover UI controls and distinguish resource pressure from missing Qt libraries.
- Refresh the bilingual setup guide, media examples and attribution, including Qt translation notices. No new editing tools in this candidate.
- Основной редактор устанавливается из исходников, с проверкой хешей четырёх пакетов. Сборка компьютерного зрения описана отдельно.
- После отказа запуска рабочего потока управление возвращается пользователю. Уточнены сообщения о нехватке памяти и сбоях загрузки Qt.
- Обновлены инструкции, демонстрация и сведения о лицензиях переводов Qt. Набор инструментов монтажа сохранён.

## 2.0.0rc3 · Local release candidate / Локальная проверка

- The frozen Windows launcher checks required Visual C++ runtime files and the versions of selected Qt libraries before loading the interface. A mixed installation now has a specific recovery message. The Windows build targets CPython 3.14.11 x64 and Qt 6.12.1.
- A bounded, in-memory preview copy lets Qt FFmpeg show all 14 frames of a short variable-rate test clip with B-frames. The original file stays unchanged. See [RC3 test scope](docs/RC3.md).
- Сборка для Windows проверяет наличие библиотек Visual C++ и согласованность версий основных DLL Qt до запуска интерфейса. Для смешанных комплектов добавлена подсказка по восстановлению. Целевая среда — CPython 3.14.11 x64 и Qt 6.12.1.
- В отдельной проверке короткого ролика с переменной частотой и B-кадрами Qt FFmpeg показал все 14 кадров с помощью ограниченной копии в памяти. Исходный файл сохраняется. [Границы проверки RC3](docs/RC3.md).
- [Distribution review / Условия распространения](LICENSE_AUDIT.md) · [Dependencies / Состав компонентов](DEPENDENCIES.md)

## 2.0.0rc2 · Local evaluation

- Choose a text service per task, test its output and review each request. Cloud and loopback start off. Local media processing works without a key.
- Correct the first frame step after seeking. Preserve project portability across Windows file time representations. Bound raw frame decoding and update Windows dependencies.
- Проверка задачи, выбор модели, системное хранение ключа и отзыв доступа. Исправлен шаг после перемотки и перенос проектов. [Подробности и ограничения](docs/RC2.md).

## 2.0.0rc1 · Local release candidate

- Pause removal leaves a cut untouched when there are no long pauses in the selected span and explains missing audio before decoding.
- Если в выделенном фрагменте нет длинных пауз, редактор сохраняет его без изменений. Для видео без звука появляется подсказка.

- Review an editable storyboard from text, select shots or a local image engine, then add timed captions and optional narration.
- Manage verified local weight copies separately from engine files. Expanded bilingual edit proposals. Windows native playback, smaller frozen runtime and pinned source dependencies.
- Монтаж по сценарию с ручным выбором кадров, субтитрами и диктором. Управление проверенными копиями моделей. Новые команды помощника, системное воспроизведение Windows и облегчённая сборка.

## 2.0.0a4.post4–5 · Editing tools

- Two caption tracks, interview selections, batch clip changes, local rendering checks and expanded model diagnostics.
- Две дорожки субтитров, монтаж интервью, пакетная правка клипов, дополнительные проверки рендера и локальных моделей.

## 2.0.0a4.post3 · Local test build

- Refine hard cuts in short clips with source timestamps during the same FFmpeg pass. Keep the sparse fallback on minimal builds and longer sources.

## 2.0.0a4.post2 · Local test build

- Collect an editable project, variants, referenced media and LUTs into a verified folder.
- Load ordered source or timeline cuts from UTF-8 CSV and TSV across multiple variants.
- Replace selected speech intervals with a tone on the final mix. Rename speaker labels without rewriting dialogue.

## 2.0.0a4.post1 · Local test build

- Paired export sizes are visible in both languages on the scrollable export form.
- Compare camera and external audio by waveform, accept or reject a proposed alignment and undo it.
- Paste one property across a track. Shift captions with their words, preserve ASS line breaks, and soften audio cuts.
- Batch ranges use bounded receipt pages. Cancellation after publish preserves the file receipt. Validate sources before output.
- Export both product layouts from the catalog. Keep a whole picture over a blurred background. See [the workflow guide](docs/FREE.md).

## 2.0.0a4 · Local test build

Batch export for ranges and paired canvases, exact-match Whisper JSON alignment, separate crash sessions, conflict detection and bounded media previews. See [the workflow guide](docs/ALPHA4.md). No public binary release.

## 2.0.0a3.post3 · Memory admission update

- Count independent decoder contexts and reserve space for format depth, reversal, frame queues and working-set variation.
- Use probed source dimensions before selecting an encoder. The profile screen only knows the timeline size. Estimates are not OS memory limits.
- Refuse excessive renders before staging, including direct API exports. Preserve user-selected resolution and sound.

## 2.0.0a3.post2 · Local update

- Give recovery steps in Russian and English. New editor error records contain the time and a category code only. Diagnostic details are local and may identify files.
- Format assistant suggestions as three timed outlines. The model cannot execute suggestions. Check plot and continuity before editing.

## 2.0.0a3.post1 · Local update

- Step through actual video timestamps, including variable frame rate material.
- Rank complete interview segments across the full transcript and avoid repeated answers.
- Verify local model files on a cancellable worker, then save preferences atomically.
- Verify the embedded ZIP before extraction and stream its contents without another in-memory copy.
- Install alongside the first Alpha 3. Existing directories are never upgraded in place.

## 2.0.0a3 · Private evaluation

* Added the Studio menu, command finder, Simple and Pro workspaces, source highlights and transcript-based Shorts selection.
* Added catalogue-to-video workflows for local CSV, XLSX and media folders, reusable brand settings and source-frame covers.
* Preserved variant sets across saves and v1 dual-format conversion. Added recovery fallback and missing-file suggestions.
* Added conditional reuse of short repeated visuals, resource checks before heavy tasks and tighter controls on tool invocation. GPU failure does not trigger a replay of a full export.
* Added separate model and dependency ledgers and local packaging notices. Unsigned binaries remain on hold for redistribution.
* [Что изменилось и как проверить / How to try Alpha 3](docs/ALPHA3.md) · [Known limits](docs/RELEASE.md).

## 2.0.0a2 · Private evaluation

* Added sequential concat, eligible stream copy, lossless segment reuse, bounded media analysis caching and a faster full-frame integrity pass.
* Added five resource profiles, local GGUF proposals, SD.cpp material generation, Russian and English timed audio, tracking, person mattes and an NCNN upscale comparison.
* Kept older projects and explicit confirmation for editor actions. Preserved alternate timelines through undo. Improved dark and light controls.
* [Known limits and operating instructions](docs/ALPHA2.md).

## 2.0.0a1 · Local development branch

- Qt desktop editor, multiple tracks, source monitor and rendered proxy.
- Optional local TTS and ASR, captions, recipe permissions, automatic cut suggestions.
- Export receipts, resumable batches, FFmpeg stream validation and Windows evaluation packages.
- Known limits, test coverage and redistribution gates are tracked in [release notes](docs/RELEASE.md).

## 1.0.0 · 2026-12-29

- First standalone release. Folder import, natural sorting and an English/Russian desktop editor. / Первый самостоятельный выпуск. Импорт папки, естественная сортировка и двуязычное окно редактора.
- Reusable JSON timelines, batch mode, five transition choices, separate crop anchors and two aspect ratios. / Проекты JSON, пакетный монтаж, пять вариантов склейки, настройка обрезки и два формата кадра.
- Source audio, looping bed, timed captions, SRT and clean copies. / Звук клипов, зацикленный фон, подписи, SRT и чистые копии.
- H.264/AAC, optional hardware encoders, output verification and overwrite protection. / Аппаратные кодеры по выбору, проверка результата и защита готовых файлов.
- Procedural demo, two example projects and an offline test suite. / Встроенная демонстрация, два проекта и тесты.
