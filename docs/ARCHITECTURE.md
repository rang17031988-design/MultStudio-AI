# Architecture and build

The Qt UI owns the active History. Each accepted change validates a complete document. Import threads only post signal data. A foreground export disables editing. The monitor plays one source or a cached low-resolution composite. Cache keys cover canvas options and media timestamps. Exiting clears this process's cache on normal shutdown.

**Planning.** auto samples small frames, ranks contrast and changes, rejects similar fingerprints, estimates beats and rotates ranked segments for variants. This does not understand narrative meaning. vision estimates two smoothed crop anchors. speech checks file digests before running local tools. No shared server is required.

**Rendering.** edit resolves local sources through the v1 project guard. filters compiles typed settings into an FFmpeg filter graph. It converts source time to output frame numbers, positions pictures, mixes audio and embeds sanitized ASS. output uses a temporary directory, validates the completed streams and publishes to a new name. jobs records hashes after each completed file. A crash during one file requires rendering that file again.

**Developing.** Use a clean Python 3.14 x64 environment with the pinned requirements-windows-314.lock and the OpenCV build from BUILD-RC4.md. Run `python -m unittest discover -s tests -v` with FFmpeg 8+ available. Qt checks require QT_QPA_PLATFORM=offscreen and a disposable MS_HOME. Launch `python launcher.py --self-check` only with those settings. Unit tests create local synthetic sources.

**Windows packaging.** Install PyInstaller 6.22.3 using a clean virtual environment with its base Python licence available. Use PowerShell from the repository root and supply new absolute directories for output. No automatic upload step.

```powershell
.\packaging\freeze.ps1 -Destination $freeze -Working $temp
python packaging\bundle.py "$freeze\MultStudioAI" $release
```

The packaging step needs the .NET Framework 4 x64 compiler and SPDX licence texts. It fetches missing text files from the versioned SPDX data repository into the build temp area. Keep audio tools external. Check binary notices before distribution. Silent installation uses --silent --target with a new absolute directory. Uninstaller starts a helper and exits. Check actual files after helper completion. A helper may remain in system temp.

## Alpha 3 module map

| Concern | Code path | Invariant |
|---|---|---|
| Application | studio, welcome, widgets, player, tracks | The active document and alternate variants belong to one History. Project media remain outside application directories. |
| Save and recover | edit.read_bundle, save, checkpoint, restore, locate | Validate alternate documents. Use root-relative media names. Preserve a same-folder recovery fallback. Confirm unique-name relinks before applying. |
| Source analysis | auto, insights, vision | Local sampling and ranked suggestions. Human review decides which moment to keep. |
| Spoken material | speech, transcript, transcript_ui, dub | Model output and source words are data. Cue edits must preserve time boundaries. A translated voice track is separate from face animation. |
| Brand and products | catalog, brand, cover, catalog_ui | Validate bounded local data tables and file associations. Templates create ordinary timeline documents. Save standalone covers with fresh names. |
| Local inference | copilot, inference, generate, admission, resources | Check configured binaries, file digests and resource estimates. Serialize heavy tasks in the supported Windows session. Tool processes still run with normal user permissions. |
| Final output | filters, segments, output, jobs | Compile a graph, optionally reuse eligible material, encode, check streams and move a verified result into a new destination. |

The repeat optimisation only handles a strict whole-number visual unit. Unsupported layouts use the ordinary graph. A separate bounded session cache stores eligible FFV1 intermediates. Each mechanism has its own cost. Use [the diagnostic API](API.md) to check which path ran.

### Distribution checks

The freeze omits several unused modules. The bundler invokes `tooling/notices.py` against the copied application's actual Python archive and package metadata. The generated inventory and upstream notices accompany the executable. Verify the SHA-256 list and installer payload independently on the exact build. Match a source archive to its Git commit and audit the intended history before distributing Git refs. See [the licence audit](../LICENSE_AUDIT.md).

The optional [workflow](../.github/workflows/test.yml) is manual and limited to a public repository on a standard Ubuntu runner. It runs syntax, local link and selected standard-library tests only. It has read access, no deployment step and no artifact upload. Local Windows and FFmpeg integration tests remain separate.

## Поток данных и сборка

Интерфейс управляет историей проекта. Изменения проходят валидацию и могут быть отменены. Модуль screenplay делит текст на сцены и создаёт обычный редактируемый документ. Модуль library управляет отдельными копиями весов и перед удалением сверяет их с эталоном. Фоновые задачи возвращают результат сигналом Qt. Модуль output формирует граф FFmpeg и проверяет готовые потоки, а jobs ведёт квитанции завершённых файлов. Возобновление работает для целых результатов очереди. Отдельный незавершённый файл потребуется считать заново.

[Build steps / Сборка и проверки](DEVELOPMENT.md) · [Local API / Программный интерфейс](API.md)


## Optional services / Дополнительные сервисы

Ctrl+Alt+M opens connections. Begin with all network options off. Assign only trusted servers. The application stores API credentials separately from project files. Each HTTP operation requires consent and may incur provider fees. See [task routing](CONNECTIONS.md).

Нажмите Ctrl+Alt+M для выбора модели. Монтаж работает без ключей. Для каждого сетевого обращения редактор запросит согласие. Поставщик может взимать плату. [Процедура и ограничения](CONNECTIONS.md).
