# Local models and external programs · Alpha 3

For the engine, conversion and voice ledgers see [model licences](../MODEL_LICENSES.md). The reference configurations below describe local evaluation options. Availability in a dialog does not establish that a given model will work on your hardware.

## Перед первым запуском

* В меню «Шаблоны → Производительность» выберите режим нагрузки. При дефиците видеопамяти попробуйте короткий фрагмент на CPU. Для тяжёлой генерации и увеличения одновременно запускайте только одну задачу на сеанс. Переключение на другой режим после отказа требует решения пользователя.
* Для экспериментального видео начните с 384×256, 17 кадров, совместимых UNet, VAE и T5. Нужен запас памяти и места под промежуточные файлы. Потоковый режим Vulkan для компактной модели требует оценки свободной VRAM не ниже 2688 МиБ. На других настройках требования выше. Если проверка не пройдена, не отключайте её.
* Для перевода текста субтитров выберите локальную GGUF. Проверьте числа, имена и отрицания. Для речи и результатов распознавания откройте [инструкцию](SPEECH.md).


Подключайте только проверенные официальные сборки. «Речь и текст → Локальные модели» позволяет выбрать исполняемый файл и веса. Повторный выбор отключает модуль. «Шаблоны → Модели и оборудование» показывает состояние подключений. Загружать веса в проект или включать их в Git не нужно. Наличие файла и совпадение контрольной суммы не доказывают совместимость.

| Component | Configuration used for evaluation | Upstream terms and caveats |
|---|---|---|
| Speech recognition | [whisper.cpp](https://github.com/ggml-org/whisper.cpp) 1.8.2, [multilingual base / small Q5_1](https://huggingface.co/ggerganov/whisper.cpp), 148 / 190 MB, CPU | MIT. English-only base.en does not cover Russian. Check translation and word boundaries manually. |
| Speech synthesis | [Piper](https://pypi.org/project/piper-tts/) CLI with [Denis medium](https://huggingface.co/rhasspy/piper-voices/blob/main/ru/ru_RU/denis/medium/MODEL_CARD), [legacy Piper](https://github.com/rhasspy/piper) with [LJSpeech](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/ljspeech/medium). About 63 MB per voice plus adjacent .onnx.json | Current CLI GPL-3.0-or-later. Legacy CLI MIT with GPL eSpeak components. Denis card lists CC0 for the dataset. Check each voice individually before redistribution. |
| Assistant | [llama.cpp](https://github.com/ggml-org/llama.cpp), llama-completion.exe, [Qwen2.5 1.5B](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) / [0.5B](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) Instruct Q4_K_M, 1117 / 491 MB | MIT runtime, Apache-2.0 model cards. CPU, 1536 tokens, model file plus estimated 400 MiB. LLM Lite is optional. Only bounded editor actions can be proposed. |
| Images | [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp), sd-cli.exe and [SD 1.5 Q4_0](https://huggingface.co/second-state/stable-diffusion-v1-5-GGUF) about 1.57 GB | MIT runtime, CreativeML Open RAIL-M weights with use restrictions. A compatible Vulkan GPU is recommended. |
| Experimental video | Same sd-cli with [Wan 2.1 T2V 1.3B Q4_0](https://huggingface.co/samuelchristlie/Wan2.1-T2V-1.3B-GGUF), [UMT5 XXL Q3_K_S](https://huggingface.co/city96/umt5-xxl-encoder-gguf), [Wan VAE](https://huggingface.co/Comfy-Org/Wan-2.1). Approximately 4 GB across three files | Apache-2.0 on the selected cards. The reduced-memory Vulkan mode uses disk-backed weights. A T2V model cannot validate image-to-video. |
| Reference video | [Wan VACE 1.3B v3 Q4_0](https://huggingface.co/calcuis/wan-1.3b-gguf), 1.35 GB, with the same VAE and T5. See the [runtime examples](https://github.com/leejet/stable-diffusion.cpp/blob/master/docs/models/wan.md). | The repository declares Apache-2.0. Experimental. The original, unversioned GGUF lacked the required patch weight. Use a compatible conversion. |
| Face detection | [YuNet](https://huggingface.co/opencv/face_detection_yunet), original March 2023 ONNX, 233 kB, CPU | MIT. Optional for video tracking. Face identity is never inferred or stored. |
| Human masking | [PP-HumanSeg](https://huggingface.co/opencv/human_segmentation_pphumanseg), March 2023 ONNX, 6.2 MB. CPU via OpenCV DNN | Apache-2.0. Segments a person, without identifying them. |
| Upscale | [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) and [NCNN Vulkan CLI](https://github.com/xinntao/Real-ESRGAN-ncnn-vulkan), animevideov3 2× and x4plus 4×. Select a matched .bin and .param pair | BSD-3-Clause project and MIT CLI. Check individual weights and third-party runtime notices separately. Test on a short clip first. |

The editor keeps model references outside project documents. Configure each executable and weight only from a trusted source. Check whether a model or its sidecar changed before reconnecting. SHA-256 pins apply to selected executables and weights, including NCNN parameter pairs. Pinning does not authenticate the first selection or dependencies. Keep adjacent DLLs and voice configurations intact and trusted. The editor never needs an API key to use these tools. Loading a model consumes local resources. Hardware choices are estimates, not minimum specification guarantees. External licenses stay separate from the editor's MIT license.


[Connections / Сетевые подключения](CONNECTIONS.md) · [Local requirements / Локальные требования](SIZES.md)
