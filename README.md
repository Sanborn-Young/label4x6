# label4x6

A small Windows desktop tool that turns a shipping or return label PDF into a
true **4 x 6 inch** label and prints it, with special care for thermal label
printers (≈203 dpi).

Carriers and marketplaces often hand you a label on a full letter-size page,
sideways, sometimes with extra stickers or instructions on the same sheet.
`label4x6` finds the label, stands it upright, and puts it on a 4x6 page at
100% scale, so barcodes print at their real size.

## Features

- **Open any label PDF** and see the original page next to the 4x6 result.
- **Automatic crop:** finds the inked area of the page. If the sheet holds
  separate blocks (for example a label plus a battery sticker), it picks the
  largest one.
- **Adjustable crop:** drag the red box's edges or corners, drag inside it to
  move it, draw a new box, or click one of the blue detected blocks to choose it.
- **Automatic rotation** from the direction of the text, with a manual override
  and a ↻ Turn button.
- **True size by default:** the label isn't enlarged unless you tick
  *Enlarge to fill*.
- **Print straight from the app** to any installed printer. Label and thermal
  printers are picked first.
  - The label is drawn at the printer's exact resolution (for example
    812 x 1218 dots at 203 dpi).
  - It prints in pure black and white with no smoothing, so barcodes stay crisp
    and scannable.
  - **Properties…** opens your printer driver's own settings (paper size, darkness, and so on).
- **Save 4x6 PDF:** saves the result as a vector PDF with an auto-numbered filename.

## Requirements

- Windows 10 or 11
- Python 3.10 or newer, with Tkinter (included in the standard python.org installer)
- The packages listed in `requirements.txt`:
  [PyMuPDF](https://pymupdf.readthedocs.io/), Pillow and pywin32

## Install

```
git clone https://github.com/Sanborn-Young/label4x6.git
cd label4x6
pip install -r requirements.txt
```

## Use

```
python label4x6.py
```

or open a file straight away:

```
python label4x6.py "my return label.pdf"
```

1. Click **Open PDF…** and choose your label.
2. Check the red box on the left. Adjust it if needed.
3. Check the 4x6 preview on the right. Use **Rotate** or **↻ Turn** if it's sideways.
4. Choose your printer. The first time, click **Properties…** and set the paper
   size to 4x6 in (100 x 150 mm).
5. Click **Print**.

## Tips for thermal printers

- If the printer's paper size is smaller than 4x6, the label is shrunk to fit,
  and the status bar shows the percentage. Set the paper to 4x6 in
  **Properties…** to print at full size.
- If the print looks too light or too heavy, change the black/white cut-off
  (`v > 160`) in `print_doc()` inside `label4x6.py`. A lower number gives
  lighter, thinner lines and a higher number gives darker, heavier ones.

## Optional: build a standalone .exe

```
pip install pyinstaller
pyinstaller --onedir --windowed label4x6.py
```

The app ends up in `dist\label4x6\`. A `--onefile` build makes a single exe of
about 40 MB, but it takes a few seconds longer to start.

## Privacy

Label PDFs contain names and addresses. This tool works only on your own
computer and sends nothing anywhere. `.gitignore` excludes `*.pdf` so you don't
commit a real label by accident.

## License

[GNU AGPL-3.0](LICENSE). This project uses PyMuPDF, which is licensed under
AGPL-3.0.
