# Timeline v1 / Монтажный лист

[Examples / Примеры](../examples/README.md)

UTF-8 JSON, maximum 256,000 bytes. Use relative paths inside the project directory, with forward slashes. Extra keys cause an error. Durations use seconds and round to the nearest frame at 30 fps. / Сохраните JSON в UTF-8, до 256 000 байт. Пути считаются от каталога JSON. Посторонние поля вызывают ошибку. Время в секундах округляется до ближайшего кадра при 30 кадрах/с.

```json
{
  "version": 1,
  "mode": "both",
  "size": 720,
  "transition": "fade",
  "overlap": 0.4,
  "scenes": [
    {"file": "intro.jpg", "duration": 2, "caption": "First light"},
    {"file": "river.mp4", "start": 1, "duration": 4, "gain": 0.8}
  ]
}
```

This example needs a photo and a clip of at least five seconds. Result = 2 + 4 − 0.4 = 5.6 s, or 168 frames. / Нужны фото и видео от пяти секунд. Результат длится 5,6 секунды, всего 168 кадров.

| Key / Поле | Values and defaults / Значения и умолчания |
|---|---|
| version, scenes | Required, 1 and 1–24 ordered shots / Обязательны, версия 1 и от 1 до 24 сцен |
| mode | **portrait**, landscape, both / вертикально, горизонтально, оба |
| size | 360, 540, 720, **1080** px on the short side / короткая сторона |
| fit | **contain** pads / поля, cover crops / обрезка |
| transition | **cut**, fade, wipeleft, slideleft, circleopen / склейка, наплыв, шторка, сдвиг, круг |
| overlap | cut = 0, otherwise 0.4 by default, up to 3 s. Every shot must exceed its combined overlaps. / Сцена должна быть длиннее суммы переходов на её краях. |
| music, music_gain | Optional looping audio path, 0–2, default 0.17 / Звук по кругу, множитель громкости |
| normalize | **true** targets −16 LUFS in one pass on material ≥3 s. Short mixes use a peak limiter. / Целевая громкость приблизительная. До 3 с применяется ограничитель пиков. |
| srt | Optional local UTF-8 SubRip, max 2 MB, final timeline times. Use instead of scene captions. / Внешний SRT на весь монтаж, без подписей сцен. |

## Scene / Сцена

| Key / Поле | Meaning / Значение |
|---|---|
| file | Required. MP4/MOV/MKV/WebM/M4V/AVI or still PNG/JPG/JPEG/WebP / Обязательное видео или фото |
| start | 0 by default, zero for stills / Начало фрагмента, для фото всегда 0 |
| duration | 0.1–3600 s. Remaining clip length or 3 s for a photo. / Остаток видео или 3 секунды для фото |
| gain | 0–3, default 1, zero mutes / Громкость, 0 выключает |
| x, y | cover only. 0 left/top, 0.5 center, 1 right/bottom / Положение области обрезки от 0 до 1 |
| caption | Up to 180 characters, plain text. Changes halfway through each transition. / До 180 символов, смена в середине перехода |

Audio files / Форматы звука — WAV, M4A, MP3, FLAC, OGG, AAC. Use short captions that fit the narrower frame. / Для вертикальных кадров подойдут короткие подписи.

## Commands / Команды

```sh
python -m multstudio init clips
python -m multstudio check clips/project.json
python -m multstudio render clips/project.json -o output --device auto --clean
python -m multstudio batch clips -o runs
```

`init` writes a new project from one folder. `check` probes metadata and estimates duration. `batch` processes each top-level JSON, writes one subfolder per project and returns failure after processing the rest if any job fails. `--clean` adds uncaptioned versions only when captions exist.

`init` создаёт JSON из содержимого папки. `check` читает характеристики и рассчитывает время. `batch` берёт все JSON верхнего уровня, сохраняет результаты по подпапкам и при ошибке одного задания продолжает остальные с итоговым кодом ошибки. `--clean` добавляет чистые копии при наличии подписей.

`--device` supports cpu, auto, nvenc, qsv, amf and videotoolbox. Auto probes encoders in that order starting at nvenc, then falls back to CPU before rendering. No retry on render failure. Filters use the CPU. / В режиме auto программа выбирает доступный аппаратный кодер, при отсутствии использует CPU. Эффекты рассчитывает процессор. Повторного запуска при ошибке нет.

Export is SDR H.264, 30 fps, AAC stereo 48 kHz, plus a separate SRT when present. Input support depends on installed codecs. Use conventional SDR footage with one audio and one video stream. No HDR color management. / Результат — MP4 H.264 SDR, 30 кадров/с, AAC стерео 48 кГц, отдельный SRT при наличии. Поддержка зависит от сборки FFmpeg. Рекомендуются SDR и по одной видео- и аудиодорожке. Управление цветом HDR не предусмотрено.
