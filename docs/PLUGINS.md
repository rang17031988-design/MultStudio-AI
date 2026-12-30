# Extensions • API 1

Use **Templates → Apply recipe** and pick [amber.recipe.json](../examples/amber.recipe.json) after selecting a clip. Review each value and grant permission once. The result changes the clip via History. Undo the edit or discard the project. An export suggestion is consumed by the next confirmed export or discarded when the project changes. The extension cannot run in the background.

* Each JSON recipe is at most 16 KB. api must be 1. name is display text. permissions must exactly match settings keys.
* video permits a subset of typed colour, denoise and framing changes. audio covers voice, fades and gain. transition selects a built-in effect and duration. export proposes format, codec and rate. See extensions.SCOPE and tests/test_extensions.py.
* No dynamic Python loading, no access to networks or directories and no executable commands in recipes. New filter kernels require ordinary code review and a new build. Local speech executables have separate trust decisions in the Models dialog. Disconnect a tool from that dialog. Third-party binaries run with your user's permissions.
* Save reusable canvas and style settings with Save preset. Only existing schema keys pass. 3D LUT files must be inside the media root. RGB tables are parsed and reconstructed in a private working directory.

## Alpha 3 example

```json
{
  "api": 1,
  "name": "Warm interview",
  "permissions": ["video", "audio"],
  "settings": {
    "video": {"look": "warm", "contrast": 1.05},
    "audio": {"gain": 0.9}
  }
}
```

Save as UTF-8 JSON, select a visual clip with sound, choose **Templates → Apply recipe** and review the two permissions. Inspect the clip after applying. Undo once to restore the previous edit. If the clip is muted or silent, gain changes will have little or no audible effect.

[Brand profiles](CATALOG.md) describe reusable style and project assets. A recipe only changes approved settings on the current clip and can suggest export options. Neither format loads a Python module. There is no binary plugin ABI in this alpha. Use the [source API](API.md) for your own audited automation.

## Neural presets

To constrain a local trial to the installed 2× model, open this recipe with a video selected.

~~~json
{"api":1,"name":"Inspect details","permissions":["neural"],"settings":{"neural":{"scale":2}}}
~~~

Only 2 and 4 are valid. These presets cannot be combined with other grants. A second dialog offers a one-second trial and the option to cancel. A recipe never supplies executable paths, model names, weights or commands.
