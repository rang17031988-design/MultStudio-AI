"""Offline reference downloads. Sizes are original file bytes, never RAM estimates.

Sources: release archives, tested model files and their public revisions listed
in MODEL_LICENSES.md. A pin identifies bytes, not any permission to redistribute.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class File:
    name: str
    size: int | None
    sha: str | None
    source: str
    # For bundled files the archive digest and its unpacked digest differ.
    installed: tuple = ()

    def present(self, hashes):
        if self.installed:
            return all(h in hashes for h in self.installed)
        return bool(self.sha and self.sha in hashes)


@dataclass(frozen=True)
class Model:
    name: str
    terms: str
    memory: tuple
    files: tuple
    runtime: tuple = ()
    needs: tuple = ()


def hf(repo, revision, path, size, sha):
    return File(
        path.split("/")[-1],
        size,
        sha,
        f"https://huggingface.co/{repo}/blob/{revision}/{path}",
    )


def release(repo, tag, filename, size, sha, *installed):
    return File(
        filename, size, sha, f"https://github.com/{repo}/releases/tag/{tag}", installed
    )


WHISPER = release(
    "ggml-org/whisper.cpp",
    "v1.8.2",
    "whisper-bin-x64.zip",
    3832432,
    "b1514ebc099765e39fa37eb780b92a140a94c86bb0b3b3d98226b38825979732",
    "dc1648751878e91acb5cfaa69bd85cff64ede44497a108844ad9d4f106cb14e8",
)
PIPER = release(
    "rhasspy/piper",
    "2023.11.14-2",
    "piper_windows_amd64.zip",
    22477236,
    "f3c58906402b24f3a96d92145f58acba6d86c9b5db896d207f78dc80811efcea",
    "96f3da3811151580073e40bb4dd20eb0fb8115f5f5f76e2fb54282b3edfa5c1f",
)
# Wheelhouse for a clean Windows x64 CPython 3.11 venv, excluding Python itself.
PIPER_RU = (
    File(
        "flatbuffers-25.12.19-py2.py3-none-any.whl",
        26661,
        "7634f50c427838bb021c2d66a3d1168e9d199b0607e6329399f04846d42e20b4",
        "https://pypi.org/project/flatbuffers/25.12.19/#files",
    ),
    File(
        "numpy-2.2.6-cp311-cp311-win_amd64.whl",
        12907455,
        "e8213002e427c69c45a52bbd94163084025f533a55a59d6f9c5b820774ef3303",
        "https://pypi.org/project/numpy/2.2.6/#files",
    ),
    File(
        "onnxruntime-1.30.0-cp311-cp311-win_amd64.whl",
        14309136,
        "0edd0145a6e3fce8a1276491dc784d615e3c58bcb952c9b4e5c876d5c6a12ad7",
        "https://pypi.org/project/onnxruntime/1.30.0/#files",
    ),
    File(
        "packaging-26.4-py3-none-any.whl",
        140049,
        "81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2",
        "https://pypi.org/project/packaging/26.4/#files",
    ),
    File(
        "pathvalidate-3.3.1-py3-none-any.whl",
        24305,
        "5263baab691f8e1af96092fa5137ee17df5bdfbd6cff1fcac4d6ef4bc2e1735f",
        "https://pypi.org/project/pathvalidate/3.3.1/#files",
    ),
    File(
        "piper_tts-1.9.3-cp39-abi3-win_amd64.whl",
        34805038,
        "afa19c21053251dfbcacf803b8ec56c34c905a25b75b65e7a5216ac6d711bf7c",
        "https://pypi.org/project/piper-tts/1.9.3/#files",
    ),
    File(
        "protobuf-7.36.2-cp310-abi3-win_amd64.whl",
        456514,
        "a300819d441e078a5608c0d3c709796bb548136058fda017ae51d425b44fd353",
        "https://pypi.org/project/protobuf/7.36.2/#files",
    ),
)
LLAMA = release(
    "ggml-org/llama.cpp",
    "b13791",
    "llama-b13791-bin-win-cpu-x64.zip",
    27819774,
    "6a8ebb9ff26303a1d1516026c5b41f7d6db43658968a5edc743eacb748d2baf4",
    "bbe4c3cbc310a370731b695cd274d3a10b0c9e33e7ed33d729fa4913cc8e7eae",
)
SD = release(
    "leejet/stable-diffusion.cpp",
    "master-1352-400a530",
    "sd-master-400a530-bin-win-vulkan-x64.zip",
    23999917,
    "8deed846e8ca3d3aff009f64bbde37b23719b9484e8fd091382640bfecce694a",
    "4739d81ab59563f6cef35824aee8aced35e9168d122191e0a692a86e2f8e849b",
)
ESR = release(
    "xinntao/Real-ESRGAN",
    "v0.2.5.0",
    "realesrgan-ncnn-vulkan-20220424-windows.zip",
    45474481,
    "abc02804e17982a3be33675e4d471e91ea374e65b70167abc09e31acb412802d",
    "07e49f7cbb4ede01ae4dd4c399d3a7e5846e3d2085c3128eff881e55cb7b1a0c",
)


def voice(path, size, sha, json_size, json_sha):
    src = "rhasspy/piper-voices", "b35e8d70c72a6e090b48d2886a80bce91d8a9593"
    return (hf(*src, path, size, sha), hf(*src, path + ".json", json_size, json_sha))


def upscaler(stem, size, sha, param_size, param_sha, memory):
    return Model(
        stem,
        "NCNN Vulkan MIT · Real-ESRGAN BSD-3-Clause · проверьте условия весов / check model rights",
        memory,
        (
            File(stem + ".bin", size, sha, ESR.source),
            File(stem + ".param", param_size, param_sha, ESR.source),
        ),
        (ESR,),
    )


ASR = "ggerganov/whisper.cpp", "5359861c739e955e79d9a303bcbc70fb988958b1"
WAN_TERMS = "sd.cpp MIT · Apache-2.0 · 256×256 experimental Vulkan, VAE CPU"
MODELS = {
    "Whisper": Model(
        "Whisper base",
        "whisper.cpp MIT · Whisper MIT · CPU",
        (512, 0),
        (
            hf(
                *ASR,
                "ggml-base.bin",
                147951465,
                "60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe",
            ),
        ),
        (WHISPER,),
    ),
    "Whisper small": Model(
        "Whisper small Q5_1",
        "whisper.cpp MIT · Whisper MIT · CPU",
        (1024, 0),
        (
            hf(
                *ASR,
                "ggml-small-q5_1.bin",
                190085487,
                "ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb",
            ),
        ),
        (WHISPER,),
    ),
    "Piper": Model(
        "LJSpeech medium EN",
        "Legacy CLI MIT · eSpeak NG GPL · проверьте права голоса / check voice rights",
        (384, 0),
        voice(
            "en/en_US/ljspeech/medium/en_US-ljspeech-medium.onnx",
            63531379,
            "6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22",
            4972,
            "141d612cc0a95ed7efc1ca936b845c2364967f2e9217c5dbfcf69fc4d6c65860",
        ),
        (PIPER,),
    ),
    "Piper RU": Model(
        "Denis medium RU",
        "CLI GPL-3.0+ · CC0 только для данных / dataset only · check voice rights",
        (384, 0),
        voice(
            "ru/ru_RU/denis/medium/ru_RU-denis-medium.onnx",
            63221984,
            "879bc365cb14d1380e3f5ed6044162ccf54c99f6161871569b7f830aec3ce841",
            6196,
            "5891b94580ae739a8cdc5d17591db6800333f85164d13599aca893883d99b9eb",
        ),
        PIPER_RU,
    ),
    "LLM": Model(
        "Qwen2.5 1.5B Instruct Q4_K_M",
        "llama.cpp MIT · Apache-2.0 · CPU",
        (2150, 0),
        (
            hf(
                "Qwen/Qwen2.5-1.5B-Instruct-GGUF",
                "91cad51170dc346986eccefdc2dd33a9da36ead9",
                "qwen2.5-1.5b-instruct-q4_k_m.gguf",
                1117320736,
                "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
            ),
        ),
        (LLAMA,),
    ),
    "LLM Lite": Model(
        "Qwen2.5 0.5B Instruct Q4_K_M",
        "llama.cpp MIT · Apache-2.0 · CPU",
        (960, 0),
        (
            hf(
                "Qwen/Qwen2.5-0.5B-Instruct-GGUF",
                "9217f5db79a29953eb74d5343926648285ec7e67",
                "qwen2.5-0.5b-instruct-q4_k_m.gguf",
                491400032,
                "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db",
            ),
        ),
        (LLAMA,),
    ),
    "SD": Model(
        "Stable Diffusion 1.5 Q4_0",
        "sd.cpp MIT · CreativeML Open RAIL-M · ограничения использования / use restrictions",
        (1400, 1400),
        (
            hf(
                "second-state/stable-diffusion-v1-5-GGUF",
                "031b5f5df991f511b3f5fa8fed6d99048ababb69",
                "stable-diffusion-v1-5-pruned-emaonly-Q4_0.gguf",
                1566768416,
                "b8944e9fe0b69b36ae1b5bb0185b3a7b8ef14347fe0fa9af6c64c4829022261f",
            ),
        ),
        (SD,),
    ),
    "RealESRGAN": upscaler(
        "realesr-animevideov3-x2",
        1247368,
        "548a36f9c3f4ab8da56cd3b13badf23968bee207b396dad14d04b830e5f2ab2d",
        3173,
        "b88ff4f00ebf019a7fdac17fdd45a7fd3665d37509efc5baf2e4da2e24420a04",
        (1024, 700),
    ),
    "RealESRGAN 4x": upscaler(
        "realesrgan-x4plus",
        33424520,
        "713ee713b0353afaa27976f0563a64a5043bd70b9bd8936c2e26e25ebcdbcddf",
        116029,
        "35330ececcea33b6c397a72548e788d5d53becee4734c50b7fada36e89f10a86",
        (1400, 1024),
    ),
    "Video UNet": Model(
        "Wan 2.1 T2V 1.3B Q4_0",
        WAN_TERMS,
        (2100, 2688),
        (
            hf(
                "samuelchristlie/Wan2.1-T2V-1.3B-GGUF",
                "5a512b15fc35d1b67a074cfe55a591be9e9ef9b5",
                "Wan2.1-T2V-1.3B-Q4_0.gguf",
                865581280,
                "50f74e4597a214796ef9a6c8f19ae63b0046fe8b611b48d210d366a675fedcac",
            ),
        ),
        (SD,),
        ("Video VAE", "Video T5"),
    ),
    "Video Ref": Model(
        "Wan 2.1 VACE v3 1.3B Q4_0",
        WAN_TERMS + " · права на референс / reference rights",
        (2100, 2688),
        (
            hf(
                "calcuis/wan-1.3b-gguf",
                "0652f175f44055eb60cca26dd7cd89c14abe22ce",
                "wan2.1-v3-vace-1.3b-q4_0.gguf",
                1346314016,
                "c9d2ad33427cef0e485c0c32b105c3cca8a33f6bfd8249b41b9685756aed4a74",
            ),
        ),
        (SD,),
        ("Video VAE", "Video T5"),
    ),
    "Video VAE": Model(
        "Wan 2.1 VAE",
        WAN_TERMS + " · компонент / component",
        (2100, 2688),
        (
            hf(
                "Comfy-Org/Wan-2.1",
                "ddc3310a3aea914622253a6ef0f14b114ef62f3d",
                "split_files/vae/wan_2.1_vae.safetensors",
                253815318,
                "2fc39d31359a4b0a64f55876d8ff7fa8d780956ae2cb13463b0223e15148976b",
            ),
        ),
        (SD,),
    ),
    "Video T5": Model(
        "UMT5 XXL Q3_K_S",
        WAN_TERMS + " · компонент / component",
        (2100, 2688),
        (
            hf(
                "city96/umt5-xxl-encoder-gguf",
                "b535255bee98c2b0a59ea7c0ae2dcd0c6657b3b7",
                "umt5-xxl-encoder-Q3_K_S.gguf",
                2858489696,
                "f64f8d6dc4d8a24276df69d0ccea789aae686f7417950a41e6568c30cb478a5c",
            ),
        ),
        (SD,),
    ),
    "YuNet": Model(
        "YuNet 2023mar",
        "OpenCV DNN · MIT · CPU · только с разрешения / consent required",
        (256, 0),
        (
            hf(
                "opencv/face_detection_yunet",
                "main",
                "face_detection_yunet_2023mar.onnx",
                232589,
                "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
            ),
        ),
    ),
    "PP-HumanSeg": Model(
        "PP-HumanSeg 2023mar",
        "OpenCV DNN · Apache-2.0 · CPU · только с разрешения / consent required",
        (512, 0),
        (
            hf(
                "opencv/human_segmentation_pphumanseg",
                "e876e63603f6c65c1a22576bfd5fc7c07ecf9eb9",
                "human_segmentation_pphumanseg_2023mar.onnx",
                6163938,
                "552d8a984054e59b5d773d24b9b12022b22046ceb2bbc4c9aaeaceb36a9ddf24",
            ),
        ),
    ),
}


def total(files):
    """Unknown input must never become a zero-byte download."""
    count = 0
    for f in files:
        if f.size is None:
            return None
        count += f.size
    return count


def packages(keys):
    """Return each required download once, even across several selected models."""
    items = {}
    for key in keys:
        model = MODELS[key]
        for part in (model, *(MODELS[k] for k in model.needs)):
            if ESR in part.runtime:
                # The archive includes CLI, .bin and .param for both scales.
                items[ESR] = (*items.get(ESR, ()), *part.files)
            else:
                items.update(dict.fromkeys(part.files + part.runtime, ()))
    return items


def missing(keys, hashes):
    return tuple(
        f
        for f, bundled in packages(keys).items()
        if not f.present(hashes) or any(not item.present(hashes) for item in bundled)
    )


def quantity(size):
    if size is None:
        return "Неизвестно / Unknown"
    return f"{size:,} B ({size / 2**20:.2f} MiB)".replace(",", " ")


def describe(key, hashes):
    model = MODELS[key]
    parts = packages([key])
    need = missing([key], hashes)
    weights = tuple(f for k in (key, *model.needs) for f in MODELS[k].files)
    lines = [
        model.name + " · " + model.terms,
        "Модель с компонентами / Model files   " + quantity(total(weights)),
        "Загрузка с нуля / Full download   " + quantity(total(parts)),
        "Осталось для эталона / Missing   " + quantity(total(need)),
    ]
    if key == "Piper RU":
        lines.append(
            "Весов осталось / Model files left   "
            + quantity(total([f for f in weights if not f.present(hashes)]))
        )
        lines.append(
            "7 пакетов для чистого CPython 3.11 x64 на Windows. Сам Python не включён. Существующее окружение не засчитывается. / 7 packages for clean Windows x64 CPython 3.11. Python excluded. Existing environments are not deducted."
        )
    for item, bundle in parts.items():
        state = "↓" if item in need else "✓"
        lines.extend((f"{state} {item.name} · {quantity(item.size)}", item.source))
        if item.sha:
            lines.append("SHA-256 " + item.sha)
        for f in bundle:
            lines.append(f"  ZIP › {f.name} · {quantity(f.size)}")
            lines.append("  SHA-256 " + f.sha)
    return "\n".join(lines)
