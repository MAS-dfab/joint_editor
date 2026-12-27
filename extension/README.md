# Joint Editor MAS

Look at timber joints, start from one, and make your own. A fork of Chen Kasirer's
[Joint Editor](https://github.com/gramaziokohler/joint_editor) (MIT), for the MAS DFAB at ETH Zurich.

1. Open a folder in VS Code. Your own joints go there.
2. Click **Joint editor** at the bottom left of the window. The first time, it sets up its own Python with
   compas_timber: this needs the internet and a few minutes, once.
3. A tenon and mortise opens. The list at the top left has the other joints, your own, and *from two beams*.

**Looking.** On the left are the joint's numbers, each with what it does. Along the bottom are its processings: click
one to see the wood it takes, in pink, and what the machine gets. Above them, try the joint on other beams.

**Starting from one.** *Start my own from this* asks for a file name and copies the joint, with its numbers as they are
then. Its own processings stay grey; add yours after them with **+**. Undo is Ctrl+Z.

What you make is a Python file with a class that compas_timber can use like its own:

    from my_joint import MyJoint
    MyJoint.create(model, main_beam, cross_beam)

Its steps are kept in the `.fixture.json` file beside it, so keep the two together.

If Chen's Joint Editor is installed as well, disable one of the two: both open for the same files.
