# Title art of Shortshot-minus

The builder made by the *Builder release* workflow puts this art in every title folder it makes
(icon, the two backgrounds shown on the console's home screen, and the name).

| File | Used for |
|---|---|
| `icon.png` | the title's icon (`icon0.png`, 512x512) and the builder's own window/AppImage icon |
| `background.png` | the backgrounds `pic0.dds` and `pic1.dds` (3840x2160). The "Nintendo Switch 2" badge of `background_original.jpg` is painted out |
| `background_original.jpg` | the picture as it came, kept to redo `background.png` |

To change the art: replace `icon.png` and `background.png` (png or jpg, any size; the tool crops and scales them) and push.
The workflow makes the console's files from them (`ps5/tools/customize_art.py`) and packs them into the builder. The title's
name is set in the workflow's "Make the art" step (`--title`).

The picture is only a still: the console's title screen takes no video, so a .webm cannot be used.
To build without it, `--no-art` in the builder's command line; to use another folder, `--art FOLDER`.
