# Distribution boundaries

The [MIT licence](../LICENSE) covers original editor and example code. Retain the copyright and permission notice in redistributed copies. User media, optional weights, fonts and the frozen runtime have separate terms. Consult [third-party notices](../THIRD_PARTY_NOTICES.md) and [model terms](MODELS.md) before sharing materials.

For RC 4 consult the [current review](../LICENSE_AUDIT.md). The following is historical. Для RC 4 действует новый лицензионный аудит.

## What the Alpha 3 records establish

The following observations refer only to build `1905dbe`. They concern the recorded package contents. Later commits, including this documentation update, require their own release records.

| Deliverable | Verified scope | Decision |
|---|---|---|
| Source ZIP | 112 entries including the MIT text. Dependency declarations and packaging scripts are present. No Windows runtime binaries, font files, video files or model weights were identified. | The missing runtime source bundles do not apply to this ZIP by themselves. Check authorship and permissions for the visible illustrations and embedded example material before sharing. |
| Git history | 39 commits reachable from the reviewed commit. No flagged source or history entry. | Only that history was checked. Other refs, issue material and release attachments require separate review. |
| Portable ZIP | 376 files, including 105 DLLs, 37 Python extensions and two executables. The application and third-party texts are present. | Hold public distribution until the runtime checks below are resolved. |
| Installer | Its embedded archive is byte-identical to Portable. | Apply all Portable checks. Keep the installation and removal code with the corresponding release. |
| Media samples | Generated media and model assets are outside the source and Windows packages. Documentation illustrations are inside the source ZIP. | Confirm consent, source rights and generated-output terms per asset before sharing a separate sample pack. |

### Documentation assets

Seven images match the earlier evaluation build by content, including the logo, icon and comparison GIF. The three additions are `docs/alpha3.png`, `docs/alpha3.gif` and `docs/banner.png`. They show the editor with sample footage. Preserve the origin and use permissions of the depicted content together with the capture records. Screenshots do not convey licences to font files or optional models.

## Runtime review

| Component | Role | Decision |
|---|---|---|
| CPython, PySide6 and Shiboken, Qt Multimedia and their shared libraries | Runtime | Include applicable licences with a private test build. Prepare exact corresponding source and redistribution rights before publication. |
| FFmpeg tools | External PATH programs | No command line codecs bundled. Check each local build and codec patent jurisdiction. |
| OpenCV and Haar XML | Windows runtime | Includes native components and classifiers. Review their notices and video plugin separately. |
| Whisper, Piper, voices and optional model weights | Optional | User-supplied. Separate licence and integrity check. |
| System fonts | Local rendering | Reference by name. Font files are not included. |
| Examples | Generated scenes, original track and synthetic speech | Separate sample package. Review rights before distributing this package. |

## Runtime files and remaining work

1. **Qt 6.7.3.** The package inventory contains eleven Qt module DLLs, 22 plugin DLLs and 119 translation files. GPLv3 and LGPLv3 texts are present. The PySide6 and Shiboken entries in the build inventory had no separately extracted wheel notices. Confirm the exact source revisions, module-specific terms and required notices for the plugins and translations. Provide applicable source and instructions for compatible library replacement. Check replacement on a test copy.
2. **Media libraries.** Match the Qt FFmpeg DLLs and the OpenCV video plugin to separate build inputs, flags, patches, codec dependencies and applicable source or relinking materials. Preserve the individual notices in all 17 Haar classifier files. A user's FFmpeg and FFprobe commands remain external.
3. **Windows and compiled dependencies.** Confirm redistribution eligibility for the actual VC and UCRT files. Resolve Mesa, LLVM, image codecs, numerical libraries and their embedded dependencies. The inventory includes two matching copies each of OpenBLAS and one MSVCP library. Different paths can be required by the runtime. Remove no file based solely on a shared digest.
4. **Machine-readable inventory.** The build report lists file hashes and 17 library records. Library records are not a complete transitive dependency graph. PyInstaller's bootloader exception is documented in [third-party notices](../THIRD_PARTY_NOTICES.md). Mesa and LLVM still require provenance and licence review. A file without a Windows version resource may still have a version established by other evidence.

## Further references

[Runtime ledger](../DEPENDENCIES.md) · [Models and voice terms](../MODEL_LICENSES.md) · [Open release gates](../LICENSE_AUDIT.md). The package inventory reflects the actual build environment. Match it against the application files and the build-specific SBOM before any distribution decision.
