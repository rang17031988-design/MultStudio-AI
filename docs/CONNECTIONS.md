# AI models and connections · Нейросети и подключения

## Start with the local editor

Edit, preview and export without creating an account. Neither a network connection nor a model is needed for cutting. Press **Ctrl+Alt+M** in the full editor. If a command is hidden in Simple mode, switch with Ctrl+Shift+P. Use **Offline** to disable both built-in HTTP routes. Existing credentials stay in Windows until you explicitly remove them.

1. Choose **Add**. Use a short label, a provider and a model ID. Never put keys in a name, model, base URL, prompt, screenshot or project.
2. Allow **Loopback** for your own server or **Cloud** for one of the remote adapters. Enabling access does not send anything. Check the exact destination at each confirmation. Another application on this computer may relay content to a remote service. Use a trusted offline server and its locally stored models.
3. Enter your own API key only in **API key**. Listing models is optional. You can enter an ID manually when the server does not list it. **Save** binds the key in Windows Credential Manager. If storage is unavailable, the operation fails. Editing an address does not transfer a stored credential to it.
4. Choose one task and **Test task**. A short sample and its instruction are shown before sending. A successful response qualifies only that connection, model and task on your machine. It does not measure translation quality. Verify each other task separately.
5. Under **Task routing**, set an optional default and exceptions. **Save routing**. Only tasks verified with that model can use a server. Select **Local files only** to keep a task on local files. With networking disabled, change previous server assignments to local before using them again.
6. In **Text workspace** enter the text you want to send and inspect the preview. The response is editable. Open it as a screenplay to match shots. Commands go through the editor's approved actions in the assistant. For caption translation review the suggested lines before applying. Timing stays local.
7. Select an entry to edit it. Changing model, destination or key removes its previous qualification. To remove only its credential, tick **Remove saved key** and save. **Remove connection** also removes the binding. Uninstalling the editor keeps your profile.

**Cost and data.** The application charges no fee. A third party can charge for discovery, tests and use. The user's own contract with that provider applies. A chat subscription does not establish API access. Each HTTP operation needs a separate confirmation. The editor sends the task instruction, user-approved text or sample, model ID, authentication and protocol metadata. No file upload, account cookies, automatic failover, tool calls or silent retry. A timeout can follow a billable request. Check the provider before retrying. Do not send unsupported personal or confidential material.

## Краткое руководство

**Ctrl+Alt+M** открывает окно подключений. При необходимости переключите простой режим на расширенный через Ctrl+Shift+P. Для обычного монтажа не нужны аккаунт, ключи или модели. Кнопка «Автономно» отключает оба вида HTTP-подключений. Движки для локальных файлов остаются доступны. Если задаче уже назначен сервер, смените её назначение на локальное.

1. Нажмите «Добавить». Укажите название, поставщика и модель. Ключ вводите только в поле ключа. Адрес, имя и идентификатор модели хранятся в профиле.
2. Включите «На этом ПК» для доверенного локального сервера либо «Облако» для внешнего. Проверьте адрес. Сторонний процесс на компьютере тоже может пересылать данные. Пользуйтесь проверенными локальными моделями.
3. Получите список моделей или введите идентификатор вручную. Нажмите «Сохранить». Ключ сохранится в Диспетчере учётных данных Windows. При недоступном хранилище редактор не записывает ключ в файл.
4. Выберите задачу и нажмите «Проверить задачу». После согласия программа отправит короткий пример. Проверка подтверждает ответ на пример. Качество нужно оценить отдельно. Для других задач проверка проводится отдельно.
5. В «Назначениях» выберите модель по умолчанию и исключения. Сохраните назначения. Для локальных файлов задайте «Только на ПК». Новый адрес, ключ или модель потребуют новой проверки.
6. На вкладке «Работа с текстом» отредактируйте результат и при необходимости откройте его как сценарий. Команды монтажа доступны в помощнике. При переводе реплик в редакторе субтитров проверьте число строк и смысл. Время реплик хранится на компьютере.
7. Чтобы отозвать сохранённый ключ, выберите подключение, поставьте флажок удаления ключа и сохраните. Удаление подключения удалит и привязанный ключ. Обычная деинсталляция сохраняет профиль.

**Цена и передача данных.** Редактор бесплатен. Запрос списка, проверка и работа могут оплачиваться пользователем по тарифу выбранного поставщика. Подписка на чат сама по себе не даёт доступа к API. Перед каждым запросом проверьте адрес, инструкцию и текст. Внешний сервер получит также название модели и данные авторизации, если они заданы. Файлы и cookies не передаются. Переключения на другой сервис и скрытых повторов нет. При обрыве связи запрос уже мог пройти. Перед повтором уточните расход у поставщика.

## Protocols and evidence · Интерфейсы и проверка

**Local** = a real server on this Windows machine. **Fixture** = protocol, routing and refusal checks with simulated replies. No production cloud request was made. **Local** означает запуск сервера на ПК, **Fixture** означает тестовые ответы. Список сам по себе не подтверждает совместимость конкретной модели. Доступ, тариф, регион, допустимые параметры и вывод зависят от выбранного сервера.

| Provider / поставщик | Interface / интерфейс | RC 4 |
|---|---|---|
| [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) | /v1/models, /v1/chat/completions, grammar for edit and shots | Local · b13791 CPU, Qwen2.5 0.5B and 1.5B Instruct GGUF. Use 1.5B for short RU/EN drafts. Verify wording, language and count. |
| [Ollama](https://docs.ollama.com/api/chat) | /api/tags, /api/chat, no streaming, remote tags excluded | Fixture |
| [LM Studio](https://lmstudio.ai/docs/developer/openai-compat) | Local Chat Completions | Fixture |
| [ComfyUI](https://docs.comfy.org/development/comfyui-server/comms_routes) | GET /models/checkpoints, simple safetensors names. Local preset import. No execution of graphs. Только список и импорт параметров | Fixture |
| [OpenAI GPT](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) | Chat Completions, max_completion_tokens | Fixture |
| [Google Gemini](https://ai.google.dev/gemini-api/docs/openai) | v1beta OpenAI-compatible endpoint | Fixture |
| [Anthropic Claude](https://platform.claude.com/docs/en/api/messages/create) | Messages, x-api-key, anthropic-version 2023-06-01 | Fixture |
| [DeepSeek](https://api-docs.deepseek.com/) | Chat Completions | Fixture |
| [Qwen / Model Studio](https://www.alibabacloud.com/help/en/model-studio/compatibility-of-openai-with-dashscope) | Compatible mode. Select the matching authorized region and workspace | Fixture · separate from local GGUF |
| [Mistral](https://docs.mistral.ai/api/endpoint/chat) | Chat Completions | Fixture |
| Local / custom HTTPS | /models + /chat/completions appended to API base, Bearer if set | Fixture · arbitrary servers unverified |

## Thirteen task routes · 13 назначений

| Tasks / задачи | Engine / механизм |
|---|---|
| Script, text analysis, editing command classification, shot list, translation / сценарий, анализ текста, команды, план сцен, перевод | A separately tested text profile or GGUF files. Editing is limited to editor intents. Truncated and tool-bearing responses are rejected. |
| Images / изображения | Local SD model and executable |
| Video / видео | Local video pipeline, Video UNet or reference route. Check the files required by the selected mode. |
| Recognition, captions / распознавание, титры | Local Whisper or Whisper small. Select a multilingual file for Russian. |
| Speech, timed dubbing / речь, дубляж по времени | Local Piper and selected voice. This does not animate a mouth. |
| Enhancement / улучшение | Local Real-ESRGAN configurations. Check source texture and edges. |
| Video analysis / анализ видео | Local face detection for framing, YuNet or bundled Haar. No remote video understanding. |

See [model requirements](SIZES.md) and [local setup](MODELS.md). Use the editor's Models and hardware tools to inspect sizes and connect trusted local programs separately. Models and licences are not bundled. Наличие пункта в меню не подтверждает наличие весов. Проверьте оборудование, память и комплект файлов в окне моделей.

## Extension contract · Добавление адаптера

Add a typed Driver in multstudio/connections.py with a fixed base, wire type and local flag. Reuse an existing compatible wire whenever possible. For an incompatible protocol implement a model list parser, a plan_call branch and a single_text branch. Keep body formation in code, never import or evaluate a provider response. Keep egress in transport.transfer. Include an exact provider/domain policy, explicit consent, capability probes and test fixtures for refusals, malformed replies, authentication, rate limiting, timeouts, redirects and secret isolation. Register translated labels and document tested versions. Changes to HTTP methods, uploaded content or pricing scope need a separate user review. Add fixture coverage to tests/test_connections.py. Do not load scripts from projects.

Для совместимого сервера обычно достаточно профиля с собственным адресом. Для нового протокола добавьте Driver в исходники, разбор списка моделей, формирование запроса и разбор строго текстового ответа. Проверяйте адрес и согласие при каждой операции. Нужны двуязычные подписи и автономные тесты, в том числе на отказ, ошибку и отсутствие утечек. Скрипты из файлов проекта не запускаются.

A coding agent such as the [Codex SDK](https://developers.openai.com/codex/sdk/) could assist maintainers in a separately authorized checkout. RC 4 does not embed it as an editor model, start an agent, use a browser session or grant shell permissions. Для задач разработки можно отдельно оценить официальный SDK. Редактор не использует подписку или учётную запись браузера.
