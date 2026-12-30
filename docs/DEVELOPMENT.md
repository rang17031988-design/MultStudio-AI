# Development / Разработка

Use the [RC 4 Windows build procedure](BUILD-RC4.md) for all new environments. CPython 3.14.11 x64, PySide6 6.12.1, NumPy 2.6.0 and the OpenCV binding built from the pinned source are the reference combination. Historical 3.11 and 3.13 locks describe earlier editions. Do not reuse their OpenCV wheel in RC 4. Build from a trusted snapshot outside the installation. Keep test profiles, media and credentials out of Git.

Для новой среды используйте [инструкцию RC 4](BUILD-RC4.md). Списки зависимостей 3.11 и 3.13 сохранены для истории. Новая сборка использует отдельный проверенный модуль OpenCV. Профили, пользовательские файлы и ключи остаются вне Git.

[Architecture](ARCHITECTURE.md) · [API](API.md) · [Add-ons](PLUGINS.md) · [Release](RELEASE.md) · [Distribution](DISTRIBUTION.md)
