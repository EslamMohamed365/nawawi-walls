# Nawawi Wallpapers

Generates a minimal black wallpaper for each hadith of al-Arba'in al-Nawawiyyah (50 hadiths, including Ibn Rajab's additions), set in Amiri Quran.

## Requirements

- [uv](https://docs.astral.sh/uv/)
- Internet connection on the first run, to download dependencies

Python 3.10+, `khatt`, `khatt-fonts` and `pillow` are handled by uv. No system fonts needed.

## Setup

Keep both files in the same folder:

```
.
├── main.py
└── nawawi.txt
```

## Usage

```bash
uv run main.py
```

Images are saved to `~/Pictures/nawawi/` as `hadith-01.png` to `hadith-50.png`. Existing files with those names are overwritten.

```bash
uv run main.py --only 24                    # one hadith
uv run main.py --only 1 24 42               # several
uv run main.py --width 3840 --height 2160   # 4K (default 1920x1080)
uv run main.py --font scheherazade          # another font
uv run main.py --output ./out               # another folder
```

## Options

| Option | Default | Description |
| --- | --- | --- |
| `--input PATH` | `nawawi.txt` beside the script | Text file to read |
| `--output DIR` | `~/Pictures/nawawi` | Where images are saved |
| `--width N` | `1920` | Image width in pixels |
| `--height N` | `1080` | Image height in pixels |
| `--font NAME\|PATH` | `amiri-quran` | Body font: khatt name or `.ttf`/`.otf` file |
| `--title-font NAME\|PATH` | same as `--font` | Title font |
| `--only N [N ...]` | all | Hadith numbers to render |
| `--jobs N` | CPU count | Parallel processes |
| `--list-fonts` | | Print available font names and exit |

## Text format

UTF-8. A line starting with `الحديث ` begins a new hadith; the lines below it are its paragraphs.

```
الحديث الأول
<hadith text>
<source note>
```

- Lines starting with `رواه`, `حديث` or `رويناه` are drawn smaller and grey, as source notes. Tashkeel is ignored for this check.
- Text before the first title is ignored.
- Hadiths are numbered by their order in the file.

## Customising

Colours and layout are constants at the top of `main.py`:

| Constant | Controls |
| --- | --- |
| `BG`, `C_TITLE`, `C_BODY`, `C_SOURCE` | Colours (RGB) |
| `TITLE_Y`, `TITLE_SIZE` | Title position and size |
| `MAX_FONT`, `PREF_MIN_FONT` | Body font size range |
| `COLUMN_FRACS` | Text column widths to try |
| `LINE_PITCH` | Line spacing |

Sizes and positions are fractions of the image height; column widths are fractions of the width.

## Troubleshooting

| Message | Fix |
| --- | --- |
| `ملف النص غير موجود` | Put `nawawi.txt` beside `main.py`, or pass `--input` |
| `خط غير صالح` | Check the name with `--list-fonts`, or check the file path |
| `أرقام خارج النطاق` | Use numbers within the range shown |
| `النص أطول من المساحة المتاحة` | Use a larger `--height` or lower `HARD_MIN_FONT` |

## Credits

Fonts come from [khatt-fonts](https://pypi.org/project/khatt-fonts/) under the SIL Open Font License 1.1.
