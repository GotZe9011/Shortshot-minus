# Custom icon, background and name

`ps5/tools/customize_art.py` makes the files the console reads from `sce_sys/`:

| File | Size | Format |
|---|---|---|
| `icon0.png` | 512 x 512 | PNG, RGB |
| `pic0.dds`, `pic1.dds` | 3840 x 2160 | BC7_UNORM (DXGI 98), one mip |
| `param.json` | | `localizedParameters.<lang>.titleName` only |

`titleId`, `contentId` and `conceptId` are left alone on purpose: the title's own paths
(`/data/homebrew/PPSA99198`, its logs and saves) are fixed by them.

It needs Python 3, Pillow and numpy.

## Before a build

```
python3 -I ps5/tools/customize_art.py --image mi_arte.png --title "MI NOMBRE" --out mi_arte
python3 -I ps5/builder/pipeline.py --game oot.nup --out salida --model base --art mi_arte
```

`--art` copies the folder's files over the stock ones in the title's `sce_sys` (before the
console profile is written, so `attribute3` stays the profile's).

## On a folder already built

```
python3 -I ps5/tools/customize_art.py --image mi_arte.png --apply /ruta/a/PPSA99198
```

Only `sce_sys` changes: no 40 to 70 minute rebuild. Then copy the folder's `sce_sys` to the console and
register the title again in ShadowMount+ (not tested on a console: the home screen may keep the old tile
until the title is registered again).

## The game's own icon and name (from your .nup)

```
python3 -I ps5/tools/customize_art.py --from-nup oot.nup --out mi_arte
python3 -I ps5/tools/customize_art.py --from-nup oot.nup --image captura.png --out mi_arte
```

`--from-nup` reads the icon and the name the same way the builder does (`nx2/game_title.py`): the icon becomes `icon0.png` and the
name becomes the title's name. Without `--image` the backgrounds are made from the icon (blurred and darkened to fill, with the icon
in the middle); with `--image`, that picture is the background and the icon still comes from the game. Nothing is downloaded: the
pictures are in your own copy of the game. The icon in a .nup is small, so a background made from it is soft; for a sharper one
give your own 16:9 picture (a screenshot, for example) with `--image`.

Checked here only with a synthetic .nup (made for the test, not a game); with a real one the result depends on the icon it holds.

## What this does not change

The logo of the game's own start-up screen (the one drawn inside the game while it starts) is built into the kit from
`assets/longshot.png`, so it changes only by rebuilding the kit with the PS5 SDK. `--art` does not reach it.

## Options

- `--icon file`: a different picture for the icon (cropped square from the middle).
- `--pic0 file`: a different picture for `pic0.dds`; `--image` stays for `pic1.dds` and, without `--icon`, the icon.
- Pictures are scaled to fill and cropped in the middle (16:9 for the backgrounds): use 16:9 art.

## About the BC7 encoder

A small one, mode 6 only (one subset, 7-bit endpoints, 4-bit indices, endpoints on each block's main colour axis).
Checked here by decoding the output with Pillow: 47 dB PSNR on a gradient with hard lines, 51 dB on the stock
background; the header is byte-identical to the stock `pic1.dds`. A hard one-pixel line can show colour fringes.
For the best quality, encode with a real compressor (texconv, Compressonator) and pass the files to `--art`
by their names (`pic0.dds`, `pic1.dds`).

## Art built into the builder (Shortshot-minus)

In this fork the art lives in `ps5/art/` (see its README). The *Builder release* workflow makes the console's files from it
(`customize_art.py --out dist/art`), `package.py` carries them in the builder as `app/art`, and `pipeline.py` uses that folder
when `--art` is not given (`--no-art` skips it). Nothing has to be typed by the player.
