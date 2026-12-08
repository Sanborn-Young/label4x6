# label4x6

A small Windows desktop tool that turns a shipping or return label PDF into a
true **4 x 6 inch** label and prints it, with special care for thermal label
printers (≈203 dpi).

Carriers and marketplaces often hand you a label on a full letter-size page,
sideways, sometimes with extra stickers on the same sheet. `label4x6` finds the
label, stands it upright, and puts it on a 4x6 page at 100% scale, so barcodes
print at their real size.

![label4x6 main window](docs/screenshot.png)

*A sideways return label on a letter-size page (left), cropped and turned
upright on a 4x6 page (right). All names, addresses, numbers and barcodes in
this screenshot are sample data.*

## Features

- **Side-by-side preview:** the original page on the left, the 4x6 result on the right.
- **Automatic crop:** finds the label on the page. If the sheet holds separate
  blocks (for example a label plus a battery warning sticker), it picks the
  label and outlines the other blocks in blue.
- **Adjustable crop:** drag the red box's edges or corners, drag inside it to
  move it, draw a new box, or click a blue box to use that block instead.
- **Automatic rotation** from the direction of the text, with a manual override
  and a **↻ Turn** button.
- **True size by default:** the label isn't enlarged unless you tick *Enlarge to fill*.
- **Print preview** shows exactly what goes to the printer:
  - the black-and-white bitmap at the printer's own resolution (for example
    812 x 1218 dots at 203 dpi), which you can magnify to see the actual dots
  - where it lands on the paper, with the paper size, printable area and scale
  - a warning if the driver's paper size is wrong
- **Live printer status:** shows whether the printer is ready, offline, out of
  paper or has its cover open, and lists jobs already waiting in the Windows
  queue so you can delete them before they print too.
- **Crisp barcodes:** prints in pure black and white with no smoothing, the way
  thermal print heads need it.
- **Save 4x6 PDF:** saves the result as a vector PDF with an auto-numbered filename.
- **Start menu shortcut with its own icon:** installs for all Windows accounts
  (see *Install*).

## Requirements

- Windows 10 or 11
- Python 3.10 or newer, with Tkinter (included in the standard python.org installer)
- The packages listed in `requirements.txt`:
  [PyMuPDF](https://pymupdf.readthedocs.io/), Pillow and pywin32

## Install

1. Install Python from <https://www.python.org/downloads/>. Tick
   **"Add python.exe to PATH"** during setup.
2. Download this project, either with **Code ▸ Download ZIP** on this page (then
   unzip it) or with git:
   ```
   git clone https://github.com/Sanborn-Young/label4x6.git
   ```
3. Choose **A** or **B** below.

### A. Start menu shortcut (recommended)

This installs Label 4x6 for every account on the PC, with its own icon in the
Start menu.

1. Open the project folder in File Explorer.
2. Right-click **`install.ps1`** and choose **Run with PowerShell**.
3. Windows asks once for admin rights (UAC). Click **Yes**. They're needed only
   to add the shortcut to the all-users Start menu.
4. When it says *Done*, open **Start ▸ Label 4x6**.

What the installer does:
- copies the program and icon to `C:\ProgramData\Label4x6`
- downloads its own copy of PyMuPDF, Pillow and pywin32 into
  `C:\ProgramData\Label4x6\lib`, so it works for users who never installed them
- checks that the installed copy starts
- adds the **Label 4x6** shortcut to the Start menu

It needs an internet connection and takes about a minute.

**To update:** replace `label4x6.py` with the new version and run
`install.ps1` again. The Start menu always runs the installed copy in
`C:\ProgramData\Label4x6`, not the file in your project folder.

If the PowerShell window closes before you can read an error, run the installer
from a PowerShell window instead:

```
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

### B. Run it with Python

Open a terminal in the project folder and install the packages:

```
pip install -r requirements.txt
```

## How to use

Start it from **Start ▸ Label 4x6**, or run:

```
python label4x6.py
```

or open a label straight away:

```
python label4x6.py "my return label.pdf"
```

Then:

1. **Open PDF…** and choose your label. It opens in your Downloads folder,
   where marketplace and carrier labels usually land. If the file has several pages, use
   **Page** to pick the one with the label.
2. **Check the crop (left side).** The red box is what will print, and anything
   greyed out is left off.
   - If it's wrong, drag the box's edges or corners, or click one of the blue boxes.
   - **Auto crop** goes back to the automatic choice.
   - **Whole page ink** takes everything printed on the page.
3. **Check the 4x6 result (right side).** If it's sideways or upside down, use
   **↻ Turn** or choose an angle under **Rotate**.
4. **Choose your printer** at the bottom left. The dot next to it shows whether
   it's ready. The first time, click **Properties…** and set the paper size to
   **4 x 6 in (100 x 150 mm)**.
5. Click **Print…** to open the print preview. Check the paper size, the scale
   (it should say 100%) and any jobs already waiting. Then click **Print**.

Or click **Save 4x6 PDF…** to keep a copy of the label.

## Tips for thermal printers

- If the preview's scale is below 100%, the printer driver's paper is smaller
  than 4x6. Set it to 4x6 in **Properties…**.
- If the printer shows **OFFLINE**, check that it's switched on and connected.
  If you print anyway, the job waits in the Windows queue and prints when the
  printer comes back. The print preview lists waiting jobs and has a
  **Delete waiting jobs** button, so you don't end up with duplicate labels.
- Offline detection works for USB printers. With **Bluetooth** printers Windows
  usually reports "ready" even when the printer is switched off.
- If the print looks too light or too heavy, change the black/white cut-off
  (`v > 160`) in `prepare_print()` inside `label4x6.py`. A lower number gives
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
computer and sends nothing anywhere. `.gitignore` excludes PDFs and images
(except the sample screenshot in `docs/`) so you don't commit a real label by
accident.

## License

[GNU AGPL-3.0](LICENSE). This project uses PyMuPDF, which is licensed under
AGPL-3.0.
