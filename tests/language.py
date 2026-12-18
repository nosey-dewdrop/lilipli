"""check project copy without rewriting user text, archived artwork or identifiers."""
from html.parser import HTMLParser
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import assembly
import production


class StudioText(HTMLParser):
    def handle_data(self, data):
        assert data == data.lower(), data
        assert all(not c.isalpha() or c.isascii() for c in data), data

    def handle_starttag(self, tag, attrs):
        if tag == 'html':
            assert dict(attrs)['lang'] == 'en'
        for key, text in attrs:
            if key in ('title', 'placeholder', 'alt', 'aria-label'):
                self.handle_data(text)


for path in (root / 'web').glob('*.html'):
    parser = StudioText()
    parser.feed(path.read_text())
    parser.close()
    print(path.name, 'lowercase controls and accessibility text')

for name in ['front', 'back', 'remix', 'cloth', 'grain']:
    base = root / 'examples' / 'wander' / name
    packet = json.loads(base.with_suffix('.json').read_bytes())
    doc = assembly.replay(packet)['document']
    old = production.measure(base.with_suffix('.zip').read_bytes(), doc)
    new = production.measure(production.package(doc), doc)
    assert new['checksum'] == old['checksum'] == packet['source']
    assert new['seams'] == old['seams']
    assert len(new['pieces']) == len(old['pieces']) > 0
    for a, b in zip(new['pieces'], old['pieces']):
        for key in ('id', 'name', 'sew', 'cut', 'edges', 'marks', 'grain', 'fold'):
            assert a[key] == b[key], (name, key)
        assert all(tag.lower() == tag for tag in a['tags'])
    print(name, 'preserved archived names, measurements and seam graph')
