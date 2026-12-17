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


# Verified Israeli retailer product links, checked 2026-12-17.
# Retail pricing intentionally stays on each merchant’s page.
COLLECTION_OFFERS = {'wine-3': [('דרך היין',
             'https://www.wineroute.co.il/product/%d7%90%d7%a8%d7%98%d7%93%d7%99-%d7%a8%d7%99%d7%95%d7%97%d7%94-%d7%95%d7%99%d7%a0%d7%a1-%d7%90%d7%9c-%d7%a4%d7%99%d7%a1%d7%95%d7%9f-2019/',
             2019,
             None)],
 'wine-6': [('לה בושון',
             'https://lebouchontlv.co.il/product/%d7%a8%d7%9e%d7%99%d7%a8%d7%96-%d7%93%d7%94-%d7%92%d7%a0%d7%95%d7%96%d7%94-%d7%a8%d7%96%d7%a8%d7%91%d7%94/',
             2016,
             None)],
 'wine-9': [('דרך היין',
             'https://www.wineroute.co.il/product/%d7%a7%d7%95%d7%a0%d7%98%d7%99%d7%a0%d7%95-%d7%95%d7%99%d7%a0%d7%99%d7%94-%d7%90%d7%95%d7%9c%d7%99%d7%91%d7%95/',
             None,
             None)],
 'wine-12': [('פורטו וינו',
              'https://www.portovino.co.il/product-page/vega-sicilia-alion-reserva-2012',
              2022,
              None),
             ('Winston Wines',
              'https://winstonwines.co.il/product/%d7%95%d7%92%d7%94-%d7%a1%d7%99%d7%a6%d7%99%d7%9c%d7%99%d7%94-%d7%90%d7%9c%d7%99%d7%95%d7%9f/',
              2021,
              None),
             ('דרך היין',
              'https://www.wineroute.co.il/product/%d7%95%d7%92%d7%94-%d7%a1%d7%99%d7%a6%d7%99%d7%9c%d7%99%d7%94-%d7%90%d7%9c%d7%99%d7%95%d7%9f-2021/',
              2021,
              None)],
 'wine-13': [('דרך היין',
              'https://www.wineroute.co.il/product/%D7%95%D7%92%D7%94-%D7%A1%D7%99%D7%A6%D7%99%D7%9C%D7%99%D7%94-%D7%95%D7%9C%D7%91%D7%95%D7%90%D7%A0%D7%94-5-2018/',
              2018,
              None),
             ('פורטו וינו', 'https://www.portovino.co.il/product-page/vega-sicilia-valbuena-5-2013', 2018, None)],
 'wine-14': [('פורטו וינו',
              'https://www.portovino.co.il/product-page/vega-sicilia-unico-gran-reserva-2014-750ml',
              2014,
              None),
             ('דרך היין',
              'https://www.wineroute.co.il/product/%d7%95%d7%92%d7%94-%d7%a1%d7%99%d7%a6%d7%99%d7%9c%d7%99%d7%94-%d7%90%d7%95%d7%a0%d7%99%d7%a7%d7%95-2015/',
              2015,
              None)],
 'wine-16': [('פורטו וינו', 'https://www.portovino.co.il/product-page/l-ermita-priorat-2011', 2011, None)],
 'wine-17': [('שר המשקאות', 'https://www.mashkaot.co.il/products/14848', None, 'preorder')],
 'wine-18': [('דרינק סנטר',
              'https://www.drinkcenter.co.il/%d7%9c%d7%94-%d7%98%d7%a8%d7%90%d7%a1%d7%a1-%d7%a4%d7%a8%d7%99%d7%95%d7%a8%d7%90%d7%98-2019',
              2019,
              None)],
 'wine-19': [('מנו וינו', 'https://www.manovino.co.il/shop/wines/spain/?ItemID=48238', None, None),
             ('Winston Wines',
              'https://winstonwines.co.il/product/alvaro-palacios-camins-del-priorat/',
              2023,
              None),
             ('דרינק סנטר',
              'https://www.drinkcenter.co.il/%d7%a7%d7%9e%d7%99%d7%9f-%d7%93%d7%9c-%d7%a4%d7%a8%d7%99%d7%95%d7%a8%d7%90%d7%98',
              None,
              None)],
 'wine-21': [('דרך היין',
              'https://www.wineroute.co.il/product/%D7%A9%D7%9C%D7%99%D7%A9%D7%99%D7%99%D7%AA-%D7%A7%D7%9C%D7%95%D7%A1-%D7%9E%D7%95%D7%92%D7%93%D7%95%D7%A8-%D7%A0%D7%9C%D7%99%D7%9F/',
              None,
              'pack')]}
SHOP_SELECTION = [(1,
  'Castell d’Or Cava Brut אורגני',
  'Castell d’Or Organic Cava Brut',
  'sparkling',
  'מנו וינו',
  'https://www.manovino.co.il/shop/wines/spain/?ItemID=125768',
  [16]),
 (2,
  'Mounier Crémant de Bourgogne Brut',
  'Mounier Crémant de Bourgogne Brut',
  'sparkling',
  'דרך היין',
  'https://www.wineroute.co.il/product/%D7%9E%D7%95%D7%A0%D7%99%D7%95%D7%9F-%D7%A7%D7%A8%D7%9E%D7%95-%D7%93%D7%94-%D7%91%D7%95%D7%A8%D7%92%D7%95%D7%9F-%D7%91%D7%A8%D7%95%D7%98/',
  [55]),
 (3,
  'Pierre Gimonnet & Fils Gastronome',
  'Pierre Gimonnet & Fils Gastronome',
  'champagne',
  'לה בושון',
  'https://lebouchontlv.co.il/product/%d7%a4%d7%99%d7%99%d7%a8-%d7%96%d7%99%d7%9e%d7%95%d7%a0%d7%94-%d7%92%d7%a1%d7%98%d7%a8%d7%95%d7%a0%d7%95%d7%9d/',
  [18]),
 (4,
  'Dr. Loosen Dr. L Riesling',
  'Dr. Loosen Dr. L Riesling',
  'offdry',
  'דרך היין',
  'https://www.wineroute.co.il/product/%D7%93%D7%A8-%D7%9C%D7%95%D7%A1%D7%9F-%D7%A8%D7%99%D7%96%D7%9C%D7%99%D7%A0%D7%92-%D7%97%D7%A6%D7%99-%D7%99%D7%91%D7%A9/',
  [250, 251]),
 (5,
  'O Fillo da Condesa Albariño 2025',
  'O Fillo da Condesa Albariño 2025',
  'white',
  'MIVINO',
  'https://mivino.co.il/product/o-fillo-da-condesa-albarino/',
  [1, 46]),
 (6,
  'Michele Chiarlo Balena Gavi',
  'Michele Chiarlo Balena Gavi',
  'white',
  'מנו וינו',
  'https://www.manovino.co.il/shop/wines/italy/?ItemID=125773',
  [131]),
 (7,
  'Pasqua ZIN Chardonnay–Fiano',
  'Pasqua ZIN Chardonnay–Fiano',
  'white',
  'מנו וינו',
  'https://www.manovino.co.il/shop/wines/italy/?ItemID=125769',
  [5, 134]),
 (8,
  'Domaine Servin Chablis',
  'Domaine Servin Chablis',
  'white',
  'דרך היין',
  'https://www.wineroute.co.il/product/%D7%93%D7%95%D7%9E%D7%99%D7%99%D7%9F-%D7%A1%D7%A8%D7%91%D7%94-%D7%A9%D7%90%D7%91%D7%9C%D7%99/',
  [113, 150]),
 (9,
  'Celler de Capçanes Cap Sentit',
  'Celler de Capçanes Cap Sentit',
  'orange',
  'מנו וינו',
  'https://www.manovino.co.il/shop/wines/spain/?ItemID=50449',
  [50, 87]),
 (10,
  'ריף גרנאש רוזה',
  'Reef Grenache Rosé',
  'rose',
  'מנו וינו',
  'https://www.manovino.co.il/shop/wines/israel/?ItemID=134581',
  [238]),
 (11,
  'Cirelli Anarchia רוזה',
  'Cirelli Anarchia Rosé',
  'petillant',
  'מנו וינו',
  'https://www.manovino.co.il/shop/wines/italy/?ItemID=118131',
  [239]),
 (12,
  'Palter T-Selection Pinot Noir 2017',
  'Palter T-Selection Pinot Noir 2017',
  'lightred',
  'מנו וינו',
  'https://www.manovino.co.il/shop/wines/israel/?ItemID=125591',
  [128]),
 (13,
  'Vitkin Red Israeli Journey',
  'Vitkin Red Israeli Journey',
  'red',
  'לה בושון',
  'https://lebouchontlv.co.il/product/%d7%95%d7%99%d7%aa%d7%a7%d7%99%d7%9f-%d7%9e%d7%a1%d7%a2-%d7%99%d7%a9%d7%a8%d7%90%d7%9c%d7%99-%d7%90%d7%93%d7%95%d7%9d/',
  [244]),
 (14,
  'Michele Chiarlo Barbera d’Asti',
  'Michele Chiarlo Barbera d’Asti',
  'red',
  'מנו וינו',
  'https://www.manovino.co.il/shop/wines/italy/?ItemID=48299',
  [121]),
 (15,
  'Flam Classico',
  'Flam Classico',
  'red',
  'מנו וינו',
  'https://www.manovino.co.il/shop/wines/israel/?ItemID=48019',
  [25, 114]),
 (16,
  'Campo Elíseo Cuvée Alegre',
  'Campo Elíseo Cuvée Alegre',
  'red',
  'Vinoteca',
  'https://vinoteca.co.il/product/%D7%A7%D7%9E%D7%A4%D7%95-%D7%90%D7%9C%D7%92%D7%A8%D7%94-%D7%98%D7%99%D7%A0%D7%98%D7%94-%D7%93%D7%94-%D7%98%D7%95%D7%A8%D7%95/',
  [65]),
 (17,
  'Château des Erles Fitou',
  'Château des Erles Fitou',
  'red',
  'Vinoteca',
  'https://vinoteca.co.il/product/%D7%A9%D7%90%D7%98%D7%95-%D7%93%D7%94-%D7%90%D7%99%D7%99%D7%A8%D7%9C-%D7%A4%D7%99%D7%98%D7%95/',
  [141]),
 (18,
  'Piedra Negra Gran Malbec',
  'Piedra Negra Gran Malbec',
  'red',
  'Vinoteca',
  'https://vinoteca.co.il/product/%D7%92%D7%A8%D7%9F-%D7%9E%D7%9C%D7%91%D7%A7-%D7%A4%D7%99%D7%99%D7%93%D7%A8%D7%94-%D7%A0%D7%92%D7%A8%D7%94/',
  [140]),
 (19,
  'Graham’s Tawny Port',
  'Graham’s Tawny Port',
  'port',
  'דרך היין',
  'https://www.wineroute.co.il/product/%D7%A4%D7%95%D7%A8%D7%98-%D7%92%D7%A8%D7%94%D7%9E%D7%A1-%D7%98%D7%90%D7%95%D7%A0%D7%99/',
  [148, 247]),
 (20,
  'Williams & Humbert Don Guido 20 Year Old Pedro Ximénez',
  'Williams & Humbert Don Guido 20 Year Old Pedro Ximénez',
  'sherry',
  'דרך היין',
  'https://www.wineroute.co.il/product/%d7%a9%d7%a8%d7%99-%d7%a4%d7%93%d7%a8%d7%95-%d7%a1%d7%95%d7%9c%d7%a8%d7%94-20-%d7%a9%d7%a0%d7%94/',
  [147])]

# Inline labels are localized; brand names and the verified product URL do not change.
RETAIL_COPY = {
 'he': ('מבחר מחנויות יין בישראל', 'יינות מחנויות מקומיות, בנפרד מהאוסף האישי, עם מתכונים שמתאימים להם.', 'מחיר, בציר וזמינות עדכניים בדף החנות.', 'איפה קונים בישראל', 'לקנייה אצל', 'מתאים למתכונים', 'יינות מתאימים מחנויות בישראל', 'הזמנה מוקדמת בלבד', 'מארז של 3 בקבוקים', 'בציר', 'דרך היין', 'מנו וינו', 'לה בושון', 'שר המשקאות', 'פורטו וינו', 'דרינק סנטר'),
 'en': ('Wines from Israeli shops', 'A separate selection from local wine shops, with recipes to serve alongside.', 'See the shop for current prices, vintages and availability.', 'Where to buy in Israel', 'Shop at', 'Recipe pairings', 'Wine pairings from Israeli shops', 'Preorder only', 'Pack of 3 bottles', 'Vintage', 'Wine Route', 'Mano Vino', 'Le Bouchon', 'Sar HaMashkaot', 'Porto Vino', 'Drink Center'),
 'es': ('Vinos de tiendas de Israel', 'Una selección aparte de tiendas locales, con recetas para acompañar cada vino.', 'Consulta el precio, la añada y la disponibilidad en la tienda.', 'Dónde comprar en Israel', 'Comprar en', 'Recetas para acompañar', 'Vinos de tiendas de Israel para acompañar', 'Solo en reserva anticipada', 'Lote de 3 botellas', 'Añada', 'Wine Route', 'Mano Vino', 'Le Bouchon', 'Sar HaMashkaot', 'Porto Vino', 'Drink Center'),
 'ca': ('Vins de botigues d’Israel', 'Una selecció a part de botigues locals, amb receptes per acompanyar cada vi.', 'Consulta el preu, l’anyada i la disponibilitat a la botiga.', 'On comprar a Israel', 'Compra a', 'Receptes per acompanyar el vi', 'Vins de botigues d’Israel per maridar amb el plat', 'Només amb reserva anticipada', 'Lot de 3 ampolles', 'Anyada', 'Wine Route', 'Mano Vino', 'Le Bouchon', 'Sar HaMashkaot', 'Porto Vino', 'Drink Center'),
 'sv': ('Viner från israeliska butiker', 'Ett separat urval från lokala vinbutiker, med recept som passar till.', 'Se butikens sida för aktuellt pris, årgång och lagerstatus.', 'Här kan du köpa vinet i Israel', 'Köp hos', 'Recept som passar till', 'Viner från israeliska butiker som passar till', 'Endast förbeställning', 'Paket med 3 flaskor', 'Årgång', 'Wine Route', 'Mano Vino', 'Le Bouchon', 'Sar HaMashkaot', 'Porto Vino', 'Drink Center'),
 'fr': ('Vins de cavistes en Israël', 'Une sélection de cavistes locaux, distincte de la collection personnelle, avec des recettes à servir en accompagnement.', 'Consultez la boutique pour le prix, le millésime et la disponibilité.', 'Où acheter en Israël', 'Acheter chez', 'Recettes à servir avec ce vin', 'Vins de cavistes en Israël à servir avec ce plat', 'Précommande uniquement', 'Lot de 3 bouteilles', 'Millésime', 'Wine Route', 'Mano Vino', 'Le Bouchon', 'Sar HaMashkaot', 'Porto Vino', 'Drink Center'),
}
RETAIL_STYLE_KEYS = 'sparkling champagne offdry white orange rose petillant lightred red port sherry'.split()
RETAIL_STYLES = {
 'he': ('מבעבע', 'שמפניה', 'לבן חצי יבש', 'לבן', 'כתום', 'רוזה', 'רוזה מבעבע קלות', 'אדום קל', 'אדום', 'פורט מתוק', 'שרי מתוק'),
 'en': ('Sparkling', 'Champagne', 'Off-dry white', 'White', 'Orange', 'Rosé', 'Lightly sparkling rosé', 'Light red', 'Red', 'Sweet port', 'Sweet sherry'),
 'es': ('Espumoso', 'Champán', 'Blanco semiseco', 'Blanco', 'Naranja', 'Rosado', 'Rosado ligeramente espumoso', 'Tinto ligero', 'Tinto', 'Oporto dulce', 'Jerez dulce'),
 'ca': ('Escumós', 'Xampany', 'Blanc semisec', 'Blanc', 'Taronja', 'Rosat', 'Rosat lleugerament escumós', 'Negre lleuger', 'Negre', 'Porto dolç', 'Xerès dolç'),
 'sv': ('Mousserande', 'Champagne', 'Halvtorrt vitt', 'Vitt', 'Orange', 'Rosé', 'Lätt mousserande rosé', 'Lätt rött', 'Rött', 'Sött portvin', 'Söt sherry'),
 'fr': ('Effervescent', 'Champagne', 'Blanc demi-sec', 'Blanc', 'Orange', 'Rosé', 'Rosé légèrement pétillant', 'Rouge léger', 'Rouge', 'Porto doux', 'Xérès doux'),
}
RETAIL_CSS = '''
.retail-jump,.retail-link{display:inline-block;align-content:center;min-height:44px;padding:5px 12px;border:1px solid var(--line);border-radius:9px;font-size:.9rem;font-weight:750;text-decoration:underline;text-underline-offset:3px;max-width:100%;overflow-wrap:anywhere}
.retail-jump{margin-block:4px 0;background:var(--card,var(--surface));}
.retail-link{background:var(--shade,var(--tint));}
.retail-jump:hover,.retail-link:hover{box-shadow:inset 0 0 0 1px currentColor}
.retail-selection{margin-block:32px 0;padding-block:24px;border-block-start:1px solid var(--line)}
.retail-selection h2,.retail-card h3,.retail-recipe h2{margin:0;line-height:1.2;overflow-wrap:anywhere;text-wrap:pretty}
.retail-selection h2{font-size:clamp(1.5rem,4vw,2rem)}
.retail-selection p{margin:8px 0;color:var(--muted,var(--ink));}
.retail-grid{padding:0;margin:18px 0 0;list-style:none;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr));gap:12px;align-items:stretch}
.retail-card,.retail-offers,.retail-recipe{min-width:0;border:1px solid var(--line);border-radius:13px;background:var(--card,var(--surface));padding:14px;overflow-wrap:anywhere}
.retail-card{display:flex;flex-direction:column;align-items:flex-start;gap:8px}
.retail-card:target{outline:2px solid var(--focus,var(--ink));outline-offset:2px}
.retail-card h3{font-size:1.05rem;}
.retail-card .retail-kind{margin:0;font-size:.78rem;font-weight:750;}
.retail-card .retail-link{margin-block-start:auto;}
.retail-pairs,.retail-offers ul,.retail-recipe ul{margin:0;padding-inline-start:20px;}
.retail-pairs a,.retail-recipe a{display:inline-block;padding-block:4px;text-decoration:underline;text-underline-offset:3px;}
.retail-pair-label{font-size:.8rem;font-weight:750;margin:0;}
.retail-offers{margin-block:12px 0;background:var(--shade,var(--tint));}
.retail-offers ul{list-style:none;padding:0;display:flex;flex-wrap:wrap;gap:7px;margin-block:9px 0;}
.retail-offers .retail-link{background:var(--card,var(--surface));display:inline-block;align-content:center;}
.retail-offers small{display:block;margin-top:7px;color:var(--muted,var(--ink));}
.retail-recipe{margin-block:0 14px;background:var(--tint,var(--surface));}
.retail-recipe h2{font-size:1rem;}
@media print{.retail-recipe{display:none}}
'''


def add_once(page, target, replacement, location):
    page, count = re.subn(target, replacement, page, count=1, flags=re.S)
    check(count == 1, f'Could not insert retailer links in {location}')
    return page


def merchant_link(shop, url, prefix, label=''):
    from urllib.parse import urlsplit
    parsed = urlsplit(url)
    allowed = {'www.wineroute.co.il', 'lebouchontlv.co.il', 'www.portovino.co.il',
               'winstonwines.co.il', 'www.mashkaot.co.il', 'www.drinkcenter.co.il',
               'www.manovino.co.il', 'mivino.co.il', 'vinoteca.co.il'}
    check(parsed.scheme == 'https' and parsed.netloc in allowed and bool(parsed.path.strip('/')),
          'Invalid retailer destination')
    return (f'<a class="retail-link" href="{escape(url)}" rel="noreferrer">{prefix} '
            f'<bdi>{escape(shop)}</bdi>{label} <span aria-hidden="true">↗</span></a>')


def install_retail():
    from html import unescape
    stylesheet = ROOT / 'wines/israel-retail.css'
    check(not stylesheet.exists(), 'Retail stylesheet already exists')
    stylesheet.write_text(RETAIL_CSS, encoding='utf-8')
    css = '<link rel="stylesheet" href="/wines/israel-retail.css"/></head>'
    check(set(COLLECTION_OFFERS) <= wine_ids, 'Retailer offers reference an unknown wine')
    for lang in langs:
        title, intro, caveat, where, buy, pairs, recipe_heading, preorder, pack, vintage, *stores = RETAIL_COPY[lang]
        merchant_labels = dict(zip(RETAIL_COPY['he'][10:], stores))
        style_labels = dict(zip(RETAIL_STYLE_KEYS, RETAIL_STYLES[lang]))
        wine_dir = route('wines', lang)
        wine_path = ROOT / wine_dir.strip('/') / 'index.html'
        wine = wine_path.read_text(encoding='utf-8')
        matched = {}
        entries = []
        for i, he_label, label, style, shop, url, recipes in SHOP_SELECTION:
            name = escape(he_label if lang == 'he' else label)
            links = []
            for rid in recipes:
                check(str(rid) in recipe_ids, f'Unknown pairing recipe: {rid}')
                if rid not in matched:
                    target = route('recipes', lang, f'r/{rid}/')
                    path = ROOT / target.strip('/') / 'index.html'
                    recipe_html = path.read_text(encoding='utf-8')
                    heading = re.search(r'<h1\b[^>]*>(.*?)</h1>', recipe_html, re.S)
                    check(heading, f'Could not read title of {target}')
                    recipe_name = escape(unescape(re.sub(r'<[^>]+>', '', heading[1])).replace('\xad', ''))
                    matched[rid] = (path, recipe_html, recipe_name, [])
                _, _, recipe_name, back = matched[rid]
                back.append((i, name))
                links.append(f'<li><a href="{route("recipes", lang, f"r/{rid}/")}"><bdi>{recipe_name}</bdi></a></li>')
            buy_button = merchant_link(merchant_labels.get(shop, shop), url, buy)
            entries.append(f'<li class="retail-card" id="shop-wine-{i}">'
                           f'<p class="retail-kind">{style_labels[style]}</p><h3><bdi>{name}</bdi></h3>'
                           f'<p class="retail-pair-label">{pairs}</p><ul class="retail-pairs">{"".join(links)}</ul>'
                           f'{buy_button}</li>')
        for rid, (path, recipe, _, back) in matched.items():
            refs = ''.join(f'<li><a href="{wine_dir}#shop-wine-{i}"><bdi>{name}</bdi></a></li>' for i, name in back)
            extra = (f'<section class="retail-recipe" aria-labelledby="retail-recipe-title">'
                     f'<h2 id="retail-recipe-title">{recipe_heading}</h2><ul>{refs}</ul></section>')
            recipe = add_once(recipe, r'<div class="recipe-grid[^"]*">', lambda m: extra + m[0], path)
            path.write_text(recipe.replace('</head>', css, 1), encoding='utf-8')
        for card, offers in COLLECTION_OFFERS.items():
            buttons = []
            for shop, url, year, kind in offers:
                details = [s for s in (f'{vintage} {year}' if year else None,
                                       {'preorder': preorder, 'pack': pack, None: None}[kind]) if s]
                qualifier = ' · ' + ' · '.join(details) if details else ''
                buttons.append(f'<li>{merchant_link(merchant_labels.get(shop, shop), url, buy, qualifier)}</li>')
            block = (f'<div class="retail-offers"><strong>{where}</strong><ul>{"".join(buttons)}</ul>'
                     f'<small>{caveat}</small></div>')
            wine = add_once(wine, rf'(<li class="wine" id="{card}">(?:(?!</details>).)*)(</div></details></li>)',
                            lambda m: m[1] + block + m[2], wine_path)
        jump = f'<a class="retail-jump" href="#israel-shops">{title} <span aria-hidden="true">↓</span></a>'
        wine = add_once(wine, r'<p class="intro">.*?</p>', lambda m: m[0] + jump, wine_path)
        section = (f'<section class="retail-selection" id="israel-shops" aria-labelledby="retail-section-title">'
                   f'<h2 id="retail-section-title">{title}</h2><p>{intro}</p><p>{caveat}</p>'
                   f'<ul class="retail-grid">{"".join(entries)}</ul></section>')
        wine = add_once(wine, r'</main>', lambda m: section + m[0], wine_path)
        wine_path.write_text(wine.replace('</head>', css, 1), encoding='utf-8')
    picker = ROOT / 'wines/language-picker.js'
    old = picker.read_text(encoding='utf-8')
    # If arriving at a retail anchor, it wins over the previously open personal card.
    old = add_once(old, r'  const hash=open\?recent:cardHash.test\(location.hash\)\?location.hash:\x27\x27;',
                   lambda m: "  const shopHash=/^#(?:israel-shops|shop-wine-\\d+)$/.test(location.hash);\n"
                             "  const hash=shopHash?location.hash:open?recent:cardHash.test(location.hash)?location.hash:'';", picker)
    picker.write_text(old, encoding='utf-8')
    print(f'Added {len(COLLECTION_OFFERS)} collection purchase areas and {len(SHOP_SELECTION)} retail wines in {len(langs)} languages')


install_retail()
