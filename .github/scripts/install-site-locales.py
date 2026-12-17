"""Install complete recipe-and-wine language pairs into the Pages staging tree."""
from html import escape
from pathlib import Path, PurePosixPath
from zipfile import ZipFile
import json
import re
import stat
import sys

ROOT = Path(sys.argv[1]).resolve()
LANGUAGES = {'he': ('עברית', 'בחירת שפה'), 'en': ('English', 'Choose language'),
             'es': ('Español', 'Elegir idioma'), 'ca': ('Català', 'Tria la llengua'),
             'sv': ('Svenska', 'Välj språk'), 'fr': ('Français', 'Choisir la langue')}
ASSETS = {f'{site}/language-picker.{fmt}' for site in ('recipes', 'wines') for fmt in ('css', 'js')}


def check(requirement, reason):
    if not requirement:
        raise ValueError(reason)


def route(site, lang, tail=''):
    return f'/{site}/' + (f'{lang}/' if lang != 'he' else '') + tail


def replace_picker(page, site, locale, langs, tail):
    anchors = ''.join(
        f'<a href="{route(site, x, tail)}" lang="{x}" hreflang="{x}"'
        + (' aria-current="page"' if x == locale else '')
        + f'>{escape(LANGUAGES[x][0])}</a>' for x in langs)
    wine = ' data-wine-switch' if site == 'wines' else ''
    name, label = LANGUAGES[locale]
    picker = (f'<details class="language-picker"{wine}><summary aria-label="{label} ({name})">'
              f'{locale.upper()} <span aria-hidden="true">▾</span></summary>'
              f'<div class="language-menu">{anchors}</div></details>')
    old = r'<a\b[^>]*class="locale"[^>]*>[^<]*</a>'
    if site == 'wines':
        old += r'<script>\(\(\)=>\{const a=document.querySelector\([^\n]*?</script>'
    page, count = re.subn(r'<details class="language-picker"[^>]*>.*?</details>|' + old,
                         lambda _: picker, page, count=1, flags=re.S)
    check(count == 1, f'Could not find locale control at {site}/{locale}/{tail}')
    page = re.sub(r'<link\b(?=[^>]*\bhreflang=")[^>]*>', '', page)
    page = re.sub(fr'<link rel="stylesheet" href="/{site}/language-picker\.css"\s*/?>', '', page)
    page = re.sub(fr'<script defer src="/{site}/language-picker\.js"></script>', '', page)
    head = ''.join(f'<link href="{route(site, x, tail)}" hreflang="{x}" rel="alternate"/>' for x in langs)
    return page.replace('</head>', head + f'<link rel="stylesheet" href="/{site}/language-picker.css"/>'
                        f'<script defer src="/{site}/language-picker.js"></script></head>', 1)


base_index = json.loads((ROOT / 'recipes/en/recipes.json').read_text())
recipe_ids = {str(i[0]) for i in base_index}
check(recipe_ids == {p.parent.name for p in (ROOT / 'recipes/en/r').glob('*/index.html')},
      'Existing English recipe index and pages differ')
wine_ids = set(re.findall(r'id="((?:wine|cocktail)-\d+)"', (ROOT / 'wines/en/index.html').read_text()))
check(wine_ids, 'Existing wine cards not found')

incoming = {}
for lang in tuple(LANGUAGES)[2:]:
    archive = Path(f'site-locales-{lang}.zip')
    if not archive.exists():
        continue
    with ZipFile(archive) as z:
        names = z.namelist()
        expected = {f'recipes/{lang}/{n}' for n in ('index.html', 'recipes.json', 'style.css', 'theme.js',
                                                   'browse.js', 'pot.svg', 'mark.svg')}
        expected |= {f'recipes/{lang}/r/{i}/index.html' for i in recipe_ids}
        expected |= {f'wines/{lang}/index.html', 'manifest.json'}
        if lang == 'es':
            expected |= ASSETS
        check(set(names) == expected and len(names) == len(expected), f'Unexpected or incomplete files in {archive}')
        check(sum(i.file_size for i in z.infolist()) < 5_000_000, f'Expanded archive too big: {archive}')
        for member in z.infolist():
            check(not member.is_dir() and not stat.S_ISLNK(member.external_attr >> 16), f'Not a regular file: {member.filename}')
        manifest = json.loads(z.read('manifest.json'))
        check(manifest == {'language': lang, 'recipes': len(recipe_ids), 'wine_cards': len(wine_ids)},
              f'Manifest differs from base site: {archive}')
        localized = json.loads(z.read(f'recipes/{lang}/recipes.json'))
        check(len(localized) == len(recipe_ids) and {str(i[0]) for i in localized} == recipe_ids,
              f'Localized recipe search index is incomplete: {archive}')
        wpage = z.read(f'wines/{lang}/index.html').decode()
        check(set(re.findall(r'id="((?:wine|cocktail)-\d+)"', wpage)) == wine_ids,
              f'Localized wine cards are incomplete: {archive}')
        for n in (i for i in names if i.endswith('.html')):
            check(re.search(fr'<html\b[^>]*\blang="{lang}"', z.read(n).decode()), f'Wrong locale in {n}')
        incoming[lang] = {n: z.read(n) for n in names if n != 'manifest.json'}

if not incoming:
    sys.exit(0)
check('es' in incoming, 'Shared language-picker assets did not ship')
langs = ['he', 'en', *incoming]
for locale_files in incoming.values():
    for n, content in locale_files.items():
        relative = PurePosixPath(n)
        path = ROOT.joinpath(*relative.parts)
        check(path.resolve().is_relative_to(ROOT) and not path.exists(), f'Unsafe or conflicting path: {n}')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
for site in ('recipes', 'wines'):
    for locale in langs:
        directory = ROOT / route(site, locale).strip('/')
        pages = [(directory / 'index.html', '')]
        if site == 'recipes':
            pages += [(p, f'r/{p.parent.name}/') for p in sorted(directory.glob('r/*/index.html'))]
        for path, tail in pages:
            raw = path.read_text()
            path.write_text(replace_picker(raw, site, locale, langs, tail))
print(f'Installed paired site locales: {", ".join(incoming)}')
