"""Static, crawlable pages for search engines (the site itself is a single-page app with #hash routes,
which Google does not index as separate pages).

Generated into site/ on every build (and git-ignored): for every language (English in rankings/, Spanish in es/,
Portuguese in pt/, Polish in pl/) one page per ranking with its own title, description and the top of the table as
plain HTML, plus the language's copy of the interactive app (xx/index.html, made from index.html) and sitemap.xml.
"""
import html
import json
import re
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://enterdesign.github.io/footballelo/"
LANGS = ("en", "es", "pt", "pl")
SLUGS = {"wc": "world-cup", "euro": "european-championship", "copa": "copa-america", "nl": "nations-league",
         "ucl": "champions-league", "el": "europa-league", "conf": "conference-league",
         "uefa": "uefa-club-competitions", "pl": "premier-league", "ekstraklasa": "ekstraklasa", "bundesliga": "bundesliga", "spain": "la-liga", "france": "ligue-1", "italy": "serie-a", "nhl": "nhl", "nba": "nba"}
LEAGUES = {"pl": "premier-league", "ekstraklasa": "ekstraklasa", "bundesliga": "bundesliga", "spain": "la-liga", "france": "ligue-1", "italy": "serie-a"}
SLUGS_BY = {
    "en": SLUGS,
    "es": {"wc": "copa-del-mundo", "euro": "eurocopa", "copa": "copa-america", "nl": "liga-de-naciones", "ucl": "liga-de-campeones",
           "el": "liga-europa", "conf": "liga-conferencia", "uefa": "competiciones-uefa-de-clubes", **LEAGUES, "nhl": "nhl", "nba": "nba"},
    "pt": {"wc": "copa-do-mundo", "euro": "eurocopa", "copa": "copa-america", "nl": "liga-das-nacoes", "ucl": "liga-dos-campeoes",
           "el": "liga-europa", "conf": "liga-conferencia", "uefa": "competicoes-de-clubes-da-uefa", **LEAGUES, "nhl": "nhl", "nba": "nba"},
    "pl": {"wc": "mistrzostwa-swiata", "euro": "mistrzostwa-europy", "copa": "copa-america", "nl": "liga-narodow", "ucl": "liga-mistrzow",
           "el": "liga-europy", "conf": "liga-konferencji", "uefa": "rozgrywki-klubowe-uefa", **LEAGUES, "nhl": "nhl", "nba": "nba"},
}
# names of the rankings in each language (titles, navigation)
SHORT = {
    "es": {"wc": "Mundial de fútbol (Copa del Mundo)", "euro": "Eurocopa", "copa": "Copa América", "nl": "Liga de Naciones",
           "ucl": "Liga de Campeones", "el": "Liga Europa", "conf": "Liga Conferencia", "uefa": "competiciones UEFA de clubes",
           "pl": "Premier League", "ekstraklasa": "Ekstraklasa", "bundesliga": "Bundesliga", "spain": "La Liga", "france": "Ligue 1", "italy": "Serie A", "nhl": "NHL", "nba": "NBA"},
    "pt": {"wc": "Copa do Mundo (Mundial)", "euro": "Eurocopa", "copa": "Copa América", "nl": "Liga das Nações",
           "ucl": "Liga dos Campeões", "el": "Liga Europa", "conf": "Liga Conferência", "uefa": "competições de clubes da UEFA",
           "pl": "Premier League", "ekstraklasa": "Ekstraklasa", "bundesliga": "Bundesliga", "spain": "La Liga", "france": "Ligue 1", "italy": "Serie A", "nhl": "NHL", "nba": "NBA"},
    "pl": {"wc": "Mistrzostwa świata", "euro": "Mistrzostwa Europy", "copa": "Copa América", "nl": "Liga Narodów",
           "ucl": "Liga Mistrzów", "el": "Liga Europy", "conf": "Liga Konferencji", "uefa": "rozgrywki klubowe UEFA",
           "pl": "Premier League", "ekstraklasa": "Ekstraklasa", "bundesliga": "Bundesliga", "spain": "La Liga", "france": "Ligue 1", "italy": "Serie A", "nhl": "NHL", "nba": "NBA"},
}
# shorter names for the titles where the navigation name is long
TITLE_SHORT = {"es": {"uefa": "clubes de la UEFA"}, "pt": {"uefa": "clubes da UEFA"}}
# English titles of the pages that match what people search for ("elo champions league", "world football elo ratings", ...)
EN_TITLES = {"uefa": "UEFA club ELO ranking – Champions, Europa & Conference League",
             "ucl": "Champions League ELO ranking – every club since {first}",
             "wc": "World football ELO ratings – national teams since {first}"}
NATIONS = {"wc", "euro", "copa", "nl"}
# Ice hockey: the football wording of the static pages is swapped for these (sport name, the noun for teams, how a game is decided)
HOCKEY = {
    "en": {"sport": ("football", "ice hockey"), "noun": "teams",
           "how": "Every team starts at 1600. After each game R ← R + K × (S − E), where E = 1 / (1 + 10^((R<sub>opponent</sub> − R) / 400)) and S is 1 for a win, 0.5 for a tie, 0 for a loss. A win in overtime or a shoot-out is a full win and a loss a full loss. K-factors by stage: {ks}."},
    "es": {"sport": ("fútbol", "hockey sobre hielo"), "noun": "equipos",
           "how": "Todos los equipos empiezan con 1600 puntos. Tras cada partido: R ← R + K × (S − E), donde E = 1 / (1 + 10^((R<sub>rival</sub> − R) / 400)) y S es 1 por victoria, 0,5 por empate y 0 por derrota. Una victoria en la prórroga o en los penaltis es una victoria completa y una derrota, una derrota completa. Factores K por fase: {ks}."},
    "pt": {"sport": ("futebol", "hóquei no gelo"), "noun": "equipes",
           "how": "Todas as equipes começam com 1600 pontos. Após cada jogo: R ← R + K × (S − E), onde E = 1 / (1 + 10^((R<sub>adversário</sub> − R) / 400)) e S é 1 por vitória, 0,5 por empate e 0 por derrota. Uma vitória na prorrogação ou nos pênaltis é uma vitória completa e uma derrota, uma derrota completa. Fatores K por fase: {ks}."},
    "pl": {"sport": ("piłki nożnej", "hokeja na lodzie"), "noun": "zespołów",
           "how": "Każdy zespół zaczyna od 1600 punktów. Po każdym meczu R ← R + K × (S − E), gdzie E = 1 / (1 + 10^((R<sub>rywala</sub> − R) / 400)), a S to 1 za zwycięstwo, 0,5 za remis i 0 za porażkę. Zwycięstwo po dogrywce lub w karnych to pełne zwycięstwo, a porażka to pełna porażka. Współczynniki K według etapu: {ks}."},
}
BASKETBALL = {
    "en": {"sport": ("football", "basketball"), "noun": "teams",
           "how": "Every team starts at 1600. After each game R ← R + K × (S − E), where E = 1 / (1 + 10^((R<sub>opponent</sub> − R) / 400)) and S is 1 for a win and 0 for a loss (there are no ties). A win in overtime is a full win and a loss a full loss. K-factors by stage: {ks}."},
    "es": {"sport": ("fútbol", "baloncesto"), "noun": "equipos",
           "how": "Todos los equipos empiezan con 1600 puntos. Tras cada partido: R ← R + K × (S − E), donde E = 1 / (1 + 10^((R<sub>rival</sub> − R) / 400)) y S es 1 por victoria y 0 por derrota (no hay empates). Una victoria en la prórroga es una victoria completa y una derrota, una derrota completa. Factores K por fase: {ks}."},
    "pt": {"sport": ("futebol", "basquete"), "noun": "equipes",
           "how": "Todas as equipes começam com 1600 pontos. Após cada jogo: R ← R + K × (S − E), onde E = 1 / (1 + 10^((R<sub>adversário</sub> − R) / 400)) e S é 1 por vitória e 0 por derrota (não há empates). Uma vitória na prorrogação é uma vitória completa e uma derrota, uma derrota completa. Fatores K por fase: {ks}."},
    "pl": {"sport": ("piłki nożnej", "koszykówki"), "noun": "zespołów",
           "how": "Każdy zespół zaczyna od 1600 punktów. Po każdym meczu R ← R + K × (S − E), gdzie E = 1 / (1 + 10^((R<sub>rywala</sub> − R) / 400)), a S to 1 za zwycięstwo i 0 za porażkę (nie ma remisów). Zwycięstwo po dogrywce to pełne zwycięstwo, a porażka to pełna porażka. Współczynniki K według etapu: {ks}."},
}
SPORTS = {"nhl": HOCKEY, "nba": BASKETBALL}
LEGAL = {"en": "Team names and logos belong to their owners and are used for information only. This is an independent fan project, not affiliated with any league or club.",
         "es": "Los nombres y logotipos de los equipos pertenecen a sus propietarios y se usan solo con fines informativos. Proyecto independiente de aficionados, sin afiliación a ninguna liga o club.",
         "pt": "Os nomes e logotipos das equipes pertencem aos seus proprietários e são usados apenas para fins informativos. Projeto independente de fãs, sem afiliação a qualquer liga ou clube.",
         "pl": "Nazwy i logotypy zespołów należą do ich właścicieli i są używane wyłącznie informacyjnie. Niezależny projekt kibiców, niepowiązany z żadną ligą ani klubem."}


def hockey(key, lang, text):
    """Swaps the football wording for ice hockey / basketball on the NHL and NBA pages."""
    if key not in SPORTS:
        return text
    a, b = SPORTS[key][lang]["sport"]
    return text.replace(a, b)
TOP = 50
e = html.escape
PAREN = re.compile(r"\s*\([^)]*\)")

# Texts of the static pages. {n} teams, {noun}, {first}/{last} seasons, {m} matches, {top} leaders, {ks} K-factors.
TX = {
    "en": {"name": "English", "all": "← All rankings", "open": "Open the interactive ranking", "top": "Top {n}", "col_name": "Name",
           "country": "Country", "region": "Region", "elo": "ELO", "matches": "Matches", "about_h": "About this football ELO ranking",
           "how_h": "How the rating works", "all_label": "All rankings", "home": "home"},
    "es": {"name": "Español", "all": "← Todos los rankings", "open": "Abrir el ranking interactivo", "top": "Top {n}", "col_name": "Nombre",
           "country": "País", "region": "Región", "elo": "Elo", "matches": "Partidos", "about_h": "Sobre este ranking Elo de fútbol",
           "how_h": "Cómo funciona la puntuación", "all_label": "Todos los rankings", "home": "inicio",
           "nouns": ("clubes", "selecciones"), "title": "Ranking Elo – {short}", "full_title": "{title}: Elo de fútbol desde {first}",
           "desc": "Ranking Elo – {short}: puntuación Elo de {n} {noun} de {first} a {last}, {m} partidos valorados. Líderes actuales: {top}. Actualizado a diario.",
           "about": ("Este es un ranking Elo de fútbol de {n} {noun}, calculado partido a partido de {first} a {last} ({m} partidos). "
                     "Cada equipo tiene una puntuación Elo continua, por lo que los valores se pueden comparar entre temporadas. El ranking se recalcula "
                     "con todo el historial de partidos y se actualiza a diario. En la versión interactiva puedes ver el historial de cada "
                     "equipo, su máxima puntuación histórica, los cambios temporada a temporada, cada partido con la puntuación posterior y comparaciones cara a cara."),
           "how": ("Todos los equipos empiezan con 1600 puntos. Tras cada partido: R ← R + K × (S − E), donde E = 1 / (1 + 10^((R<sub>rival</sub> − R) / 400)) "
                   "y S es 1 por victoria, 0,5 por empate y 0 por derrota. Un partido decidido en penaltis cuenta como victoria para el ganador de la tanda. "
                   "Factores K por fase: {ks}."),
           "shell_title": "Ranking Elo de fútbol – clubes y selecciones",
           "shell_desc": ("Ranking Elo de fútbol: Mundial, Eurocopa, Copa América, Liga de Naciones, Liga de Campeones, Liga Europa, Liga Conferencia, "
                          "Premier League, La Liga, Serie A, Bundesliga y Ligue 1. Una sola escala Elo, todos los partidos desde el principio, actualizado a diario."),
           "eyebrow": "Fútbol", "aria": "Todos los rankings",
           "lede": "Todos los equipos empiezan con 1600. Cada partido desde el primero mueve la puntuación; el método es público.",
           "noscript": "Ranking ELO de fútbol: puntuaciones ELO de selecciones y clubes, actualizadas a diario. Se necesita JavaScript para la vista interactiva; las páginas estáticas de arriba muestran la parte alta de cada ranking."},
    "pt": {"name": "Português", "all": "← Todos os rankings", "open": "Abrir o ranking interativo", "top": "Top {n}", "col_name": "Nome",
           "country": "País", "region": "Região", "elo": "Elo", "matches": "Jogos", "about_h": "Sobre este ranking Elo de futebol",
           "how_h": "Como funciona a pontuação", "all_label": "Todos os rankings", "home": "início",
           "nouns": ("clubes", "seleções"), "title": "Ranking Elo – {short}", "full_title": "{title}: Elo do futebol desde {first}",
           "desc": "Ranking Elo – {short}: pontuação Elo de {n} {noun} de {first} a {last}, {m} jogos avaliados. Líderes atuais: {top}. Atualizado diariamente.",
           "about": ("Este é um ranking Elo de futebol de {n} {noun}, calculado jogo a jogo de {first} a {last} ({m} jogos). "
                     "Cada equipe tem uma pontuação Elo contínua, por isso os valores podem ser comparados entre temporadas. O ranking é recalculado "
                     "com todo o histórico de jogos e atualizado diariamente. Na versão interativa você vê o histórico de cada equipe, a sua pontuação "
                     "máxima de todos os tempos, as variações temporada a temporada, cada jogo com a pontuação posterior e comparações frente a frente."),
           "how": ("Todas as equipes começam com 1600 pontos. Depois de cada jogo: R ← R + K × (S − E), onde E = 1 / (1 + 10^((R<sub>adversário</sub> − R) / 400)) "
                   "e S é 1 para vitória, 0,5 para empate e 0 para derrota. Um jogo decidido nos pênaltis conta como vitória para o vencedor da disputa. "
                   "Fatores K por fase: {ks}."),
           "shell_title": "Ranking Elo de futebol – clubes e seleções",
           "shell_desc": ("Ranking Elo de futebol: Copa do Mundo, Eurocopa, Copa América, Liga das Nações, Liga dos Campeões, Liga Europa, Liga Conferência, "
                          "Premier League, La Liga, Serie A, Bundesliga e Ligue 1. Uma única escala Elo, todos os jogos desde o início, atualizado diariamente."),
           "eyebrow": "Futebol", "aria": "Todos os rankings",
           "lede": "Todas as equipes começam com 1600. Cada jogo desde o primeiro move a pontuação; o método é público.",
           "noscript": "Ranking ELO de futebol: pontuações ELO de seleções e clubes, atualizadas diariamente. É preciso JavaScript para a vista interativa; as páginas estáticas acima mostram o topo de cada ranking."},
    "pl": {"name": "Polski", "all": "← Wszystkie rankingi", "open": "Otwórz interaktywny ranking", "top": "Top {n}", "col_name": "Nazwa",
           "country": "Kraj", "region": "Region", "elo": "Elo", "matches": "Mecze", "about_h": "O rankingu Elo piłki nożnej",
           "how_h": "Jak działa punktacja", "all_label": "Wszystkie rankingi", "home": "strona główna",
           "nouns": ("klubów", "reprezentacji"), "title": "Ranking Elo – {short}", "full_title": "{title}: punktacja Elo od {first}",
           "desc": "Ranking Elo – {short}: punktacja Elo {n} {noun} od {first} do {last}, ocenionych meczów: {m}. Obecni liderzy: {top}. Aktualizowany codziennie.",
           "about": ("To ranking Elo piłki nożnej dla {n} {noun}, liczony mecz po meczu od {first} do {last} ({m} meczów). "
                     "Każdy zespół ma jedną ciągłą punktację Elo, więc wartości można porównywać między sezonami. Ranking jest przeliczany z pełnej "
                     "historii meczów i odświeżany codziennie. W wersji interaktywnej zobaczysz historię punktacji każdego zespołu, jej rekord wszech czasów, "
                     "zmiany sezon po sezonie, każdy mecz z punktacją po nim oraz porównania bezpośrednie."),
           "how": ("Każdy zespół zaczyna z 1600 punktami. Po każdym meczu: R ← R + K × (S − E), gdzie E = 1 / (1 + 10^((R<sub>rywala</sub> − R) / 400)), "
                   "a S wynosi 1 za zwycięstwo, 0,5 za remis i 0 za porażkę. Mecz rozstrzygnięty w rzutach karnych liczy się jako zwycięstwo dla zwycięzcy serii. "
                   "Współczynniki K według fazy: {ks}."),
           "shell_title": "Ranking Elo piłki nożnej – kluby i reprezentacje",
           "shell_desc": ("Ranking Elo piłki nożnej: mistrzostwa świata, mistrzostwa Europy, Copa América, Liga Narodów, Liga Mistrzów, Liga Europy, Liga Konferencji, "
                          "Premier League, La Liga, Serie A, Bundesliga i Ligue 1. Jedna skala Elo, wszystkie mecze od początku, aktualizacja codziennie."),
           "eyebrow": "Piłka nożna", "aria": "Wszystkie rankingi",
           "lede": "Każdy zespół zaczyna od 1600. Każdy mecz od pierwszego przesuwa ocenę; metoda jest jawna.",
           "noscript": "Ranking ELO piłki nożnej: punktacja ELO reprezentacji i klubów, aktualizowana codziennie. Widok interaktywny wymaga JavaScriptu; statyczne strony powyżej pokazują czołówkę każdego rankingu."},
}


def url_of(key, lang):
    return f"{BASE}rankings/{SLUGS[key]}.html" if lang == "en" else f"{BASE}{lang}/rankings/{SLUGS_BY[lang][key]}.html"


def home_url(lang):
    return BASE if lang == "en" else f"{BASE}{lang}/"


def span(d):
    return d["matches"][0][0], d["matches"][-1][0]


def alternates(key=None):
    """hreflang links of a page: every language version plus x-default (English)."""
    u = (lambda l: url_of(key, l)) if key else home_url
    return [(l, u(l)) for l in LANGS] + [("x-default", u("en"))]


def describe(d, key):
    first, last = span(d)
    top = ", ".join(f"{t['name']} ({t['elo']})" for t in d["teams"][:3])
    n, m = len(d["teams"]), f"{len(d['matches']):,}"
    if key == "wc":
        return (f"World football ELO ratings and rankings of national teams: FIFA World Cup ELO ranking of {n} nations "
                f"from {first} to {last}, {m} matches rated. Top now: {top}. Updated daily.")
    if key == "uefa":
        return (f"UEFA ELO ranking of clubs: one ELO rating across the Champions League, Europa League and Conference League "
                f"({n} clubs, {m} matches from {first} to {last}). Top now: {top}. Updated daily.")
    noun = "national teams" if key in NATIONS else SPORTS[key]["en"]["noun"] if key in SPORTS else "clubs"
    return (f"{d['title']} ELO ranking: ratings of {n} {noun} from {first} to {last}, "
            f"{m} matches rated. Top now: {top}. Updated daily.")


def head(lang, title, desc, url, alts, css, ld):
    links = "\n".join(f'<link rel="alternate" hreflang="{h}" href="{u}">' for h, u in alts)
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">
{links}
<meta property="og:type" content="website">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{url}">
<meta name="twitter:card" content="summary">
<link rel="stylesheet" href="{css}">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<style>main{{max-width:960px;margin:0 auto;padding:calc(76px + env(safe-area-inset-top,0px)) 16px 60px}}table.seo{{width:100%;border-collapse:collapse;font:400 15px var(--body)}}
table.seo th{{text-align:left;font:600 15px var(--display);color:var(--mute);border-bottom:1px solid var(--rule2);padding:6px 8px}}
table.seo td{{padding:6px 8px;border-bottom:1px solid var(--rule)}}.open{{display:inline-block;margin:12px 0 18px;padding:8px 16px;background:var(--accent);color:var(--on-accent,#fff);font:700 18px var(--display)}}</style>
</head>
"""


def page(key, d, lang="en", team_links=None):
    t = TX[lang]
    url = url_of(key, lang)
    first, last = span(d)
    n, m = len(d["teams"]), f"{len(d['matches']):,}"
    ks = ", ".join(f"{e(p['label'])} {p['k']}" for p in d["phases"].values())
    if lang == "en":
        desc = describe(d, key)
        title = f"{PAREN.sub('', d['title']).strip()} ELO ranking"                 # no "(First Division 1888–1992)" in titles: they get cut by Google
        full_title = EN_TITLES[key].format(first=first) if key in EN_TITLES else hockey(key, "en", f"{title} – football ELO since {first}")
        noun = "national teams" if key in NATIONS else SPORTS[key]["en"]["noun"] if key in SPORTS else "clubs"
        nav_names = {k: s.replace("-", " ").title() for k, s in SLUGS.items()}
        about = hockey(key, "en", f"This is a football ELO ranking of {n} {noun}, rated match by match from {e(first)} to {e(last)} ({m} matches). "
                 "Every team has one continuous ELO rating, so the numbers can be compared across seasons. The ranking is rebuilt from the full "
                 "match history and refreshed daily. In the interactive version you can see the rating history of each team, its all-time high "
                 "rating, season-by-season changes, every match with the rating after it, and head-to-head comparisons.")
        how = SPORTS[key]["en"]["how"].format(ks=ks) if key in SPORTS else ("Every team starts at 1600. After each match R ← R + K × (S − E), where E = 1 / (1 + 10^((R<sub>opponent</sub> − R) / 400)) and S is 1 "
               "for a win, 0.5 for a draw, 0 for a loss. A match decided on penalties counts as a win for the shoot-out winner. "
               f"K-factors by stage: {ks}.")
        open_href, css = f"../#{key}", "../style.css"
    else:
        short = TITLE_SHORT.get(lang, {}).get(key) or PAREN.sub("", SHORT[lang][key]).strip()
        noun = SPORTS[key][lang]["noun"] if key in SPORTS else t["nouns"][1 if key in NATIONS else 0]
        title = t["title"].format(short=short)
        full_title = hockey(key, lang, t["full_title"].format(title=title, first=first))
        top = ", ".join(f"{x['name']} ({x['elo']})" for x in d["teams"][:3])
        desc = hockey(key, lang, t["desc"].format(short=short, n=n, noun=noun, first=first, last=last, m=m, top=top))
        nav_names = SHORT[lang]
        about = hockey(key, lang, t["about"].format(n=n, noun=noun, first=e(first), last=e(last), m=m))
        how = SPORTS[key][lang]["how"].format(ks=ks) if key in SPORTS else t["how"].format(ks=ks)
        open_href, css = f"../#{key}", "../../style.css"       # the app of that language is es/index.html etc.
    slugs = SLUGS_BY[lang]
    switch = " · ".join(f'<a href="{url_of(key, l)}" hreflang="{l}" lang="{l}">{TX[l]["name"]}</a>' for l in LANGS if l != lang)
    tl = team_links or {}
    name_cell = lambda n: f'<a href="{tl[n]}">{e(n)}</a>' if n in tl else e(n)          # teams with a page of their own are linked
    rows = "".join(
        f"<tr><td>{i}</td><td>{name_cell(x['name'])}</td><td>{e(x.get('country') or x.get('label') or '')}</td>"
        f"<td>{x['elo']}</td><td>{x['matches']}</td></tr>" for i, x in enumerate(d["teams"][:TOP], 1))
    nav = " · ".join(f'<a href="{slugs[k]}.html">{e(nav_names[k])}</a>' for k in slugs if k != key)
    if team_links:
        nav += f' · <a href="../{_hub_dir(lang)}/">{e(_hub_nav(lang))}</a>'
    ld = {"@context": "https://schema.org", "@type": "ItemList", "name": title, "url": url, "inLanguage": lang,
          "itemListElement": [{"@type": "ListItem", "position": i, "name": f"{x['name']} ({x['elo']})"}
                              for i, x in enumerate(d["teams"][:20], 1)]}
    region = t["region"] if key in NATIONS else t["country"]
    return head(lang, full_title, desc, url, alternates(key), css, ld) + f"""<body>
<a id="brand" href="../">Football <span>ELO</span></a>
<main>
<p class="eyebrow"><a href="../">{t["all"]}</a> · {switch}</p>
<h1 class="title" style="font-size:44px">{e(title)}</h1>
<p>{e(desc)}</p>
<a class="open" href="{open_href}">{t["open"]}</a>
<h2 style="font:700 20px var(--display);margin:6px 0">{t["top"].format(n=min(TOP, n))}</h2>
<table class="seo"><tr><th>#</th><th>{t["col_name"]}</th><th>{region}</th><th>{t["elo"]}</th><th>{t["matches"]}</th></tr>{rows}</table>
<h2 style="font:700 20px var(--display);margin:22px 0 6px">{t["about_h"]}</h2>
<p>{about}</p>
<h2 style="font:700 20px var(--display);margin:22px 0 6px">{t["how_h"]}</h2>
<p>{how}</p>
<p>{t["all_label"]}: <a href="../">{t["home"]}</a> · {nav}</p>
<p style="font:400 13px var(--body);color:var(--mute);margin-top:18px">{e(LEGAL[lang])}</p>
</main>
</body>
</html>
"""


def lang_nav(lang):
    """The EN | ES | PT | PL switch as plain links (app.js keeps the current route in them)."""
    up = "" if lang == "en" else "../"
    links = "".join(
        f'<a data-l="{l}" href="{"./" if l == lang else up + ("" if l == "en" else l + "/")}" hreflang="{l}" lang="{l}">{l.upper()}</a>' for l in LANGS)
    return f'<nav id="lang" aria-label="Language">{links}</nav>'


def _hub_dir(lang):
    import teams                                             # lazy: teams.py imports this module
    return teams.DIRS[lang]


def _hub_nav(lang):
    import teams
    return teams.HUB[lang]["nav"]


def shell(index_html, lang):
    """The copy of the interactive app for one language: the English index.html with translated metadata, static texts
    and links, loading the same app.js, i18n.js and data (window.LANG / window.ROOT select the interface language)."""
    t = TX[lang]
    h = index_html
    others = " · ".join(f'<a href="{"../" if l == "en" else "../" + l + "/"}" hreflang="{l}" lang="{l}">{TX[l]["name"]}</a>' for l in LANGS if l != lang)
    nav = (f'<nav id="seo-links" aria-label="{e(t["aria"])}" style="max-width:960px;margin:0 auto;padding:0 16px 10px;font:400 13px var(--body);color:var(--mute)">Rankings: '
           + " · ".join(f'<a href="rankings/{SLUGS_BY[lang][k]}.html">{e(SHORT[lang][k])}</a>' for k in SLUGS_BY[lang])
           + f' · <a href="{_hub_dir(lang)}/">{e(_hub_nav(lang))}</a> · {others}</nav>')
    subtitle = " · ".join(SHORT[lang][k].split(" (")[0] for k in ("wc", "euro", "copa", "nl", "ucl", "el", "conf", "uefa", "pl", "ekstraklasa", "bundesliga", "spain", "france", "italy", "nhl", "nba"))
    reps = [
        (r'<html lang="en">', f'<html lang="{lang}">'),
        (r"<title>.*?</title>", f"<title>{e(t['shell_title'])}</title>"),
        (r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{e(t["shell_desc"])}">'),
        (r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{home_url(lang)}">'),
        (r'<meta property="og:title" content="[^"]*">', f'<meta property="og:title" content="{e(t["shell_title"])}">'),
        (r'<meta property="og:description" content="[^"]*">', f'<meta property="og:description" content="{e(t["shell_desc"])}">'),
        (r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{home_url(lang)}">'),
        (r'"inLanguage":"en"', f'"inLanguage":"{lang}"'),
        (r'href="style.css"', 'href="../style.css"'),
        (r'href="style.classic.css"', 'href="../style.classic.css"'),
        (r"url\('img/home.jpg'\)", "url('../img/home.jpg')"),
        (r'<div class="eyebrow">Football</div>', f'<div class="eyebrow">{e(t["eyebrow"])}</div>'),
        (r'(<div class="subtitle">)World Cup[^<]*(</div>)', lambda m: m.group(1) + e(subtitle) + m.group(2)),
        (r'(<p class="lede" id="lede">)[^<]*(</p>)', lambda m: m.group(1) + e(t["lede"]) + m.group(2)),
        (r"← All rankings", t["all"]),
        (r'<nav id="lang".*?</nav>', lambda m: lang_nav(lang)),
        (r'<nav id="seo-links".*?</nav>', lambda m: nav),
        (r"<noscript>.*?</noscript>", lambda m: f'<noscript><p style="padding:16px">{e(t["noscript"])}</p></noscript>'),
        (r'href="update.html"', 'href="../update.html"'),
        (r'<script src="i18n.js" defer></script>', '<script src="../i18n.js" defer></script>'),
        (r'<script src="app.js" defer></script>', lambda m: f'<script>window.LANG = "{lang}"; window.ROOT = "../";</script>\n<script src="../app.js" defer></script>'),
    ]
    for pat, rep in reps:
        h = re.sub(pat, rep, h, count=1, flags=re.S)
    return h


def sitemap(extra=()):
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = [home_url(l) for l in LANGS] + [url_of(k, l) for l in LANGS for k in SLUGS] + list(extra)
    body = "".join(f"<url><loc>{u}</loc><lastmod>{day}</lastmod></url>" for u in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>\n'


def sitemap_index(names):
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    body = "".join(f"<sitemap><loc>{BASE}{n}</loc><lastmod>{day}</lastmod></sitemap>" for n in names)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</sitemapindex>\n'


def write_sitemaps(site, team_urls):
    """sitemap.xml (everything), plus the same URLs split in two files and an index of them: a fresh URL to submit when Search Console
    keeps a failed fetch of the first one."""
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    (site / "sitemap.xml").write_text(sitemap(team_urls), encoding="utf-8")
    (site / "sitemap-pages.xml").write_text(sitemap(), encoding="utf-8")
    body = "".join(f"<url><loc>{u}</loc><lastmod>{day}</lastmod></url>" for u in team_urls)
    (site / "sitemap-teams.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>\n', encoding="utf-8")
    (site / "sitemap-index.xml").write_text(sitemap_index(["sitemap-pages.xml", "sitemap-teams.xml"]), encoding="utf-8")


def generate(site):
    site = Path(site)
    for l in LANGS:
        (site / ("rankings" if l == "en" else f"{l}/rankings")).mkdir(parents=True, exist_ok=True)
    datas = {key: json.loads((site / "data" / f"{key}.json").read_text(encoding="utf-8")) for key in SLUGS if (site / "data" / f"{key}.json").exists()}
    links, team_urls = ({l: {} for l in LANGS}, [])
    if datas:
        import teams                                         # pages of single teams (teams.py imports this module)
        links, team_urls = teams.generate(site, datas)
    for key, d in datas.items():
        for l in LANGS:
            out = site / "rankings" if l == "en" else site / l / "rankings"
            (out / f"{SLUGS_BY[l][key]}.html").write_text(page(key, d, l, links[l]), encoding="utf-8")
    index = site / "index.html"
    if index.exists():
        for l in LANGS[1:]:
            (site / l / "index.html").write_text(shell(index.read_text(encoding="utf-8"), l), encoding="utf-8")
    write_sitemaps(site, team_urls)
