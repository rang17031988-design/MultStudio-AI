![MultStudio AI · Local video editing. AI by choice.](docs/banner.png)

# MultStudio AI

**Cut a video on your own PC. Decide which tools get to see it.**

[Русский](README.ru.md) · [Install from source](docs/INSTALL.md) · [Make your first cut](docs/USER_GUIDE.md) · [Troubleshooting](docs/FAQ.md) · [MIT](LICENSE)

Arrange clips on a multitrack timeline, build a rough cut from a transcript or turn a table of products into a batch of short videos. The Windows editor works without an account, a subscription or a watermark. After setup you can edit and export offline. Adding a local model or a network service is optional.

> **2.0.0rc4 · Source pre-release for Windows x64.** Start with copies of trusted clips. The basic installation needs no prebuilt MultStudio package. Computer vision needs a separate [native build](docs/BUILD-RC4.md). See [what was tested](docs/RC4.md).

![The editor showing four clips, the sequence preview, two video tracks and two audio tracks](docs/editor.png)

## From a clip to an MP4

1. Install [Python 3.14 x64](https://www.python.org/downloads/windows/), [Microsoft Visual C++ x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170) and [FFmpeg with FFprobe](https://ffmpeg.org/download.html) 8 or later. Make both tools available on PATH.
2. Extract the source archive into a new writable directory. Run **Install.cmd**, review the download prompt and open **Start.cmd**. [Offline installation](docs/INSTALL.md) uses four pinned wheels.
3. Press **Ctrl+I**. Double-click a clip to add it. Select a position on the ruler and press **Ctrl+B** to split. Use **Ctrl+Z** to undo.
4. Save the project beside your media with **Ctrl+S**. Choose **Sequence** to preview and **Ctrl+E** to export under a fresh filename. The project stores references, so keep the original clips.

<details>
<summary>Watch the four-shot Aurora sequence in the editor</summary>

![Playback in the actual editor, sampled at four frames per second](docs/editor.gif)

A 12-second example made from original graphics. The [artwork note](docs/ARTWORK.md) describes the footage and the captures.
</details>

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
