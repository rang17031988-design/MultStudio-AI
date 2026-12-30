![MultStudio AI · Local video editing. AI by choice.](docs/banner.png)

# MultStudio AI

**Free, local video editing for Windows.** Cut an interview from a transcript, arrange clips on multiple tracks or turn a product catalogue into a batch of short videos. After setup you can edit and export offline, without an editor account, a watermark or an AI model.

[Русский](README.ru.md) · [Download RC4 source ZIP](https://github.com/rang17031988-design/MultStudio-AI/releases/download/v2.0.0-rc.4/MultStudioAI-Source.zip) · [Installation](docs/INSTALL.md) · [Troubleshooting](docs/FAQ.md) · [MIT](LICENSE)

**RC4 is a source pre-release for Windows x64.** The ZIP includes setup scripts. A ready-to-run EXE is not included. [Release notes](https://github.com/rang17031988-design/MultStudio-AI/releases/tag/v2.0.0-rc.4) · [Checksums](https://github.com/rang17031988-design/MultStudio-AI/releases/download/v2.0.0-rc.4/SHA256SUMS.txt) · [Test coverage](docs/RC4.md)

## Try it with Aurora

[![Four scenes playing on the MultStudio timeline. Click to download the silent 12-second example.](docs/editor.gif)](https://github.com/rang17031988-design/MultStudio-AI/releases/download/v2.0.0-rc.4/Aurora.mp4)

[Download Aurora.mp4 · 12 seconds, silent](https://github.com/rang17031988-design/MultStudio-AI/releases/download/v2.0.0-rc.4/Aurora.mp4) · [Full editor screenshot](docs/editor.png) · [How we made the example](docs/ARTWORK.md)

1. [Install the editor](docs/INSTALL.md) with [Python 3.14 x64](https://www.python.org/downloads/windows/), the [Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170), Media Foundation and [FFmpeg with FFprobe](https://ffmpeg.org/download.html) 8+ on PATH. Extract the source ZIP into a new folder. Run **Install.cmd**, review the download prompt and open **Start.cmd**. Computer vision needs the separate [native build](docs/BUILD-RC4.md).
2. Put `Aurora.mp4` in a separate project folder. Press **Ctrl+I** to import it, then double-click the clip to add it to the timeline.
3. Select the clip, click the ruler near 6 seconds and press **Ctrl+B** to split. Undo with **Ctrl+Z**. Choose **Sequence** to preview.
4. Save the project in the media folder with **Ctrl+S**. Press **Ctrl+E** and export as `Aurora-test.mp4`. Open the new file in another player. Look for four scenes over 12 seconds. Keep the original clip alongside your project.

**Did the MP4 play to the end?** [Tell us how your first export went](https://github.com/rang17031988-design/MultStudio-AI/issues/new?template=first-export.yml). If setup stopped you, the first unclear step is useful too. [Step-by-step guide](docs/USER_GUIDE.md)

## Choose a workflow

| Goal | Start here |
|---|---|
| Cut a short interview | **Ctrl+Shift+T** opens [transcript tools](docs/SPEECH.md). Recognition requires a compatible local model. Check words and cut positions before applying. |
| Compare rough cuts | **Ctrl+M** opens auto edit. Save the main timeline and up to 19 extra variants. The main timeline is directly editable. |
| Assemble a product batch | Prepare local media and a [catalogue](docs/CATALOG.md). Check one output before queuing the rest. |
| Find a command | **Ctrl+K** searches commands. **Ctrl+Shift+P** switches between Simple and Advanced. [Editing reference](docs/GUIDE.md). |

## Optional AI, one task at a time

**Ctrl+Alt+M** opens connections. Cloud and loopback access start off. Choose an engine, test the specific task and review what would leave your PC before consenting. Compatible text endpoints can receive approved text. Provider fees may apply. We supply no API keys, credits, model weights or voices.

[Connection matrix](docs/CONNECTIONS.md) · [Local models](docs/MODELS.md) · [Terms for models](MODEL_LICENSES.md) · [Privacy](PRIVACY.md)

![Connections with cloud and loopback unchecked](docs/connections.png)

## Requirements and limits

Tests used Windows x64, 16 GB RAM, 4 GB NVIDIA laptop GPU. This is a reference configuration. Allow 2 GiB free before setup and extra space for clips, proxies and exports. Formats depend on your FFmpeg build. Use short previews before a long export. [Requirements and known issues](docs/FAQ.md).

## Build and contribute

[Build the full editor](docs/BUILD-RC4.md) · [Architecture](docs/ARCHITECTURE.md) · [Adapter development](docs/CONNECTIONS.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changes](CHANGELOG.md)

Original code and documentation use the [MIT licence](LICENSE). Preserve [NOTICE](NOTICE) and [third-party terms](THIRD_PARTY_NOTICES.md). Review [distribution conditions](LICENSE_AUDIT.md) before sharing any build. [Source dependency inventory](SBOM.cdx.json).
