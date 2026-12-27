# This copy of the joint editor

A fork of Chen Kasirer's [joint_editor](https://github.com/gramaziokohler/joint_editor), from `65b2392` (0.2.2), for
students of the MAS DFAB who look at joints and make their own, rather than develop compas_timber. His README and docs
still describe how the engine works. What is different here:

- **Existing joints.** 13 joints of compas_timber open with their numbers explained, each processing on the timeline,
  and the wood it takes in pink. *Start my own from this* writes a class that extends the joint
  (`src/joint_editor/timeline/library.py` is the list).
- **A simpler page.** One list for all joints, L / T / X, the beams it is tried on, and the timeline. No code on the
  page. Trials, analysis, sections, conditions, rolling back and a third beam are hidden, not removed
  (`extension/webview/timeline/mas.css`).
- **Our own compas_timber**, `3.0.2+mas1`, in `wheels/`: Anja Kunic's branch without her two joints, which are
  examples here. It is made from the branch `mas-joinery` of our fork of compas_timber.

Names, settings and commands are Chen's, so installing this extension replaces his, and his changes merge easily.

## To build the extension

    cd extension
    npm ci
    npx vsce package

To use another compas_timber, put its wheel in `wheels/`, change its name in `pyproject.toml`, and run `uv lock`.

## To take in Chen's changes

    git fetch upstream
    git merge upstream/main
