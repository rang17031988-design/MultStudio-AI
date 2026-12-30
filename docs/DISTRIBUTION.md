# Distribution checklist / Условия передачи

**RC 4 targets a source-only pre-release.** Source, binaries, demonstration media and external engines require separate decisions. The project MIT licence covers its own code. Preserve [NOTICE](../NOTICE), [licence](../LICENSE), the [dependency list](../DEPENDENCIES.md) and [audit](../LICENSE_AUDIT.md). Keep all notices inside each binary package. The project does not claim ownership of libraries, fonts or external models.

**RC 4 подготовлен к предварительному выпуску в виде исходного кода.** Решения по исходникам, бинарным файлам, демонстрациям и дополнительным движкам принимаются отдельно. Сохраните все условия и уведомления. Проверка файлов не даёт прав на название, патенты кодеков или чужие материалы.

## Windows x64

1. Supply the complete installer or full extracted archive with all licence texts. Keep the 6.12.1 source companion `MultStudioAI-Qt-6.12.1-Sources.zip` at the same distribution point, equally accessible at no extra charge. SHA-256 `83bc9e0da2400eb012815a919c1c32e5b232dc1e3892cd0564e28ab7704536a3`. Preserve its build and replacement instructions, manifests, attribution and sources for Qt, PySide and Shiboken. Verify coverage of any distributor patches and corresponding source before release.
2. Qt and bindings are shared libraries. On a working copy, with the editor closed, replace matching modules, plugins and bindings in `_internal/PySide6` and `_internal/shiboken6` as a coherent ABI-compatible set. Keep the x64 architecture and Python ABI. Code modifying or replacing these components may be debugged, including via reverse engineering. Do not mix individual DLLs from separate Qt patch releases. See `notices/Qt-LGPL-REPLACEMENT.txt`.
3. Supply the exact PSL source and MPL terms, all NumPy modifications, XML and third-party notices. Review the Microsoft provisions of `Python-LICENSE.txt` and `notices/MICROSOFT-RIGHTS.txt` before redistribution. The first interactive launch asks for explicit agreement to Microsoft-specific terms and stores a local digest. This mechanism alone does not establish a distributor's rights. A system Visual C++ x64 runtime is a prerequisite. No private redistribution of its DLLs is intended.
4. Check the [rebuild procedure](BUILD-RC4.md), SBOM, checksums and a clean Windows installation. Keep external FFmpeg, models, licences and any related codec patent decisions separate. Do not redistribute personal profiles, model files, working logs or API keys.

## Передача Windows-сборок

1. Рядом с полной сборкой предоставьте бесплатно архив исходников Qt с тем же уровнем доступа. Имя и сумма указаны выше. Сверьте исходники, настройки сборки и возможные изменения поставщика.
2. Совместимый комплект Qt, PySide и Shiboken можно заменить в рабочей копии. Закройте приложение, замените библиотеки и плагины согласованным набором x64 с подходящим ABI. Сохраняются права на изменение и отладку. Разные сборки Qt в одном каталоге вызывают ошибки загрузки.
3. Сохраните каталог notices, исходник списка публичных суффиксов, все лицензии, XML и описание правок NumPy. Ознакомьтесь с условиями Microsoft. Первый обычный запуск предлагает их прочитать и принять отдельно для компонентов Microsoft. В профиле сохраняется только отпечаток текста. Требуется собственное правовое основание для передачи кода Microsoft.
4. Проверьте происхождение зависимостей и контрольные суммы. Уточните применимые права по стране и способу поставки. Перед выпуском завершите проверку на чистой Windows. Внешние движки, нейросети и кодеки пользователь устанавливает отдельно.
