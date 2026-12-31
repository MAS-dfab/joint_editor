# Joint Editor

A VS Code extension to look at timber joints, start from one, and make your own. A fork of
[Joint Editor](https://github.com/gramaziokohler/joint_editor).

- Open the joints of compas_timber and see each cut, with its numbers explained.
- Start your own joint from one of them, or from two beams.
- What you make is a Python file that compas_timber can use.

## Install

The version on the VS Code Marketplace is Chen's, not this one.

1. Download the `.vsix` file from the [latest release](https://github.com/MAS-dfab/joint_editor/releases/latest).
2. In VS Code: Extensions, then `…`, then *Install from VSIX*.
3. Click **Joint editor** at the bottom left. The first time it sets up its own Python, which needs internet and a few
   minutes.


## Develop

You need [uv](https://docs.astral.sh/uv/), Node.js 22+ and VS Code.

```bash
uv sync
cd extension && npm install
```

Open this folder in VS Code and press F5: a second window opens on
[examples/](examples/) with the extension loaded and running against this
repo's `.venv`. Its log is `.joint-editor/extension.log`.

```bash
uv run pytest
uv run mypy src
cd extension && npm run typecheck
```

`cd extension && npm run package` builds a `.vsix`, with the Python wheels it
installs from. 

## License

MIT, see [LICENSE](LICENSE).
