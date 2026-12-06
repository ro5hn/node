# Writes the visitor kiosk page from build_kiosk.py into vercel/index.html
import os, re
here = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(here, 'build_kiosk.py')).read()
html = re.search(r"^HTML = r'''(.*?)'''", src, re.S | re.M).group(1)
out = os.path.join(here, '..', 'vercel', 'index.html')
open(out, 'w').write(html)
print('wrote', os.path.normpath(out), len(html), 'bytes')
