# DN Splitter

*Developed by AMW Operations - Sithruwan*

Delivery note PDF එකක හැම පිටුවක්ම JPG එකක් කරලා, ඒ පිටුවේ රතු පාට **Delivery Note No** එක file name එක විදිහට දාන tool එකක්.
ඔයාගේ PC එකේ offline වැඩ කරනවා. Internet ඕන නැහැ.

## පාවිච්චි කරන්නේ මෙහෙමයි
1. PDF file එකක් හරි කිහිපයක් හරි window එකට drag කරන්න. නැත්නම් drop box එක click කරලා select කරන්න.
2. හැම පිටුවකම number එක කියවලා list එකක පෙන්නනවා. වම් පැත්තේ PDF එකේ කපපු කොටුවයි, දකුණු පැත්තේ කියවපු number එකයි පේනවා.
   - **OK** (කොළ) – ප්‍රශ්නයක් නැහැ
   - **Check** (තැඹිලි) – digit 6ක් නැහැ, OCR එකට විශ්වාසය අඩුයි, නැත්නම් number එක හම්බවුණේ සාමාන්‍ය කොටුවෙන් එළියේ
   - **Duplicate / Missing** (රතු) – එකම number එක දෙපාරක් තියෙනවා, නැත්නම් number එකක් හම්බවුණේ නැහැ
   වැරදි number එකක් box එකේම edit කරන්න. "Show only pages to check" එක on කළාම බලන්න ඕන පිටු විතරක් පේනවා.
   කපපු කොටුව හරි **View** button එක හරි click කළාම සම්පූර්ණ පිටුව බලන්න පුළුවන්.
3. **Save JPGs** එබුවාම `273276.jpg` වගේ නම් වලින් save වෙනවා. තියෙන file එකක් කවදාවත් overwrite වෙන්නේ නැහැ. එකම නම තිබ්බොත් `_2` එකතු වෙනවා.

**Settings** එකෙන් DPI එක (150/200/300), JPG quality එක, digit ගණන, number එක පටන් ගන්න ඕන digits (optional – default එකේ check කරන්නේ නැහැ),
සහ number කොටුව තියෙන තැන (page fractions විදිහට) වෙනස් කරන්න පුළුවන්.

## Install කරන්නේ මෙහෙමයි (Windows)
1. **Python 3.10 – 3.14** ඕන එකක් ඇති (python.org එකෙන් download කරන්න). Install කරද්දී *"Add python.exe to PATH"* tick කරන්න. "tcl/tk" option එක on වෙලා තියෙන්න ඕන (ඒක default විදිහටම on).
2. මේ folder එකේ **run.bat** double-click කරන්න. පළවෙනි පාර library install වෙන්න විනාඩි 1–2ක් යනවා. ඊට පස්සේ ඉක්මනට open වෙනවා.

### Python නැතුව වැඩ කරන .exe එකක් ඕන නම්
**build.bat** run කරන්න. `dist\DNSplitter\` folder එකේ `DNSplitter.exe` එක හැදෙනවා.
ඒ folder එක ඕන තැනකට copy කරලා shortcut එකක් හදාගන්න. PDF එකක් ඒ .exe එක උඩට drop කළත් වැඩ කරනවා.

## Linux
```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```
(Debian/Ubuntu වලට `sudo apt install python3-tk` ඕන වෙනවා)

## Command line
```
python core.py input.pdf output_folder
```
