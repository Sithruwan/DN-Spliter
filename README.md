# DN Splitter

*Developed for AMW Operations *

A tool that converts every page of a delivery note PDF into a JPG and names each file after the red **Delivery Note No** printed on that page.
Runs offline on your PC. No internet connection required.

## How to Use

1. Drag one or more PDF files into the window, or click the drop box to select them.
2. It reads the number on every page and shows them in a list — the cropped region from the PDF on the left, and the detected number on the right.

* **OK** (green) – looks good
* **Check** (orange) – doesn't have 6 digits, low OCR confidence, or the number was found outside the standard region
* **Duplicate / Missing** (red) – duplicate number found, or no number detected
Edit any incorrect number directly in its box. Toggle **"Show only pages to check"** to filter down to pages that need review.
Click the cropped preview or the **View** button to inspect the full page.

3. Click **Save JPGs** to save files named like `273276.jpg`. Existing files are never overwritten — if a name already exists, `_2` is appended.

In **Settings**, you can adjust the DPI (150/200/300), JPG quality, expected digit count, starting digits (optional – not checked by default), and the number region (as page fractions).

## Installation (Windows)

1. Any version of **Python 3.10 – 3.14** works (download from python.org). Check *"Add python.exe to PATH"* during installation. Make sure the "tcl/tk" option is enabled (it is on by default).
2. Double-click **run.bat** in this folder. The first run takes 1–2 minutes to install dependencies; after that, it opens quickly.

### Standalone .exe (no Python required)

Run **build.bat**. This builds `DNSplitter.exe` inside the `dist\DNSplitter\` folder.
Copy that folder anywhere you like and create a shortcut. Dropping a PDF directly onto the `.exe` also works.

## Linux

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python app.py

```

(Debian/Ubuntu users will also need `sudo apt install python3-tk`)

## Command Line

```
python core.py input.pdf output_folder

```
