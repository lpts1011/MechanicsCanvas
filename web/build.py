"""Build the static site into a folder (standard library only, Python 3.12+).

    python web/build.py --out web/dist [--pyodide-cache DIR] [--no-pyodide]

The folder can be served as it is, from any path, for example by GitHub Pages. The engine runs
here too: it draws the small pictures on the start page and writes the worked examples, so those
can be read without JavaScript.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import shutil
import sys
import urllib.request
import zipfile
from html import escape, unescape
from pathlib import Path
from string import Template
from typing import Any
from urllib.parse import quote

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
SOURCE = ROOT / "src"
sys.path[:0] = [str(SOURCE), str(WEB)]

from pages import PAGES, Page  # noqa: E402

from mechanicscanvas import __version__, api  # noqa: E402
from mechanicscanvas.drawing.canvas import text_width  # noqa: E402
from mechanicscanvas.formatting import plain  # noqa: E402

type Json = dict[str, Any]

#: Where the site is published. Canonical links, the sitemap and shared previews need it.
BASE_URL = "https://lpts1011.github.io/MechanicsCanvas/"

STATIC_FILES = ("style.css", "worker.js", "sw.js", "manifest.webmanifest")
#: The parts of the package the page needs. The rest is the desktop app.
ENGINE_PACKAGES = ("domain", "drawing", "solver", "study")
ENGINE_MODULES = ("__init__.py", "api.py", "examples.py", "formatting.py")
ZIP_TIME = (2020, 1, 1, 0, 0, 0)

# ----- Lines of working -----------------------------------------------------------------------
# js/markup.js does the same in the browser; web/tests/pages.spec.js compares the two.

_FRACTION = re.compile(r"⟦([^⟦⟧|]*)\|([^⟦⟧|]*)⟧")
_SUBSCRIPT = re.compile(r"(?<=\w)_(\w+)")
#: The ready-made small digits of m₁ are hardly readable in many fonts.
_SMALL = re.compile(r"[₀-₉]+")
#: A number stays on one line with its unit.
_UNIT = re.compile(r"(\d) (m/s²|m/s|N/m|N|kg|cm|m|s)(?![\w/])")
_DIGITS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def markup(line: str) -> str:
    """One line of working as HTML: ``⟦a|b⟧`` is a fraction and ``f_A`` a subscript."""
    text = _UNIT.sub("\\1\u00a0\\2", escape(line))
    text = _SUBSCRIPT.sub(r"<sub>\1</sub>", text)
    text = _SMALL.sub(lambda m: f"<sub>{m[0].translate(_DIGITS)}</sub>", text)
    while _FRACTION.search(text):
        text = _FRACTION.sub(lambda m: _fraction(m[1], m[2]), text)
    return text


def _fraction(above: str, below: str) -> str:
    """A stacked fraction. The hidden signs are for screen readers and for copying."""
    return (
        f'<span class="frac"><span class="num">{_grouped(above)}</span>'
        f'<span class="sr">/</span><span class="den">{_grouped(below)}</span></span>'
    )


def _grouped(part: str) -> str:
    if " " not in re.sub(r"<[^>]*>", "", part):
        return part
    return f'<span class="sr">(</span>{part}<span class="sr">)</span>'


#: Longer runs of letters: words, or names such as sin.
_RUN = re.compile(r"[^\W\d₀-₉]{3,}")


def words_in(line: str) -> int:
    return sum("_" not in run and run not in ("sin", "cos", "tan") for run in _RUN.findall(line))


def is_equation(line: str) -> bool:
    """Whether a line is mostly formula, so that it stands out from the sentences."""
    return " = " in line and words_in(line) <= 4


def pieces(line: str) -> list[tuple[str, str]]:
    """A line of working as ``(kind, text)``: a formula at the end of a sentence gets a line of
    its own. The kinds are "mistake", "equation" and "" for a sentence."""
    if line.startswith("Common mistake:"):
        return [("mistake", line)]
    before, colon, after = line.partition(": ")
    if colon and is_equation(after) and words_in(before) > 3:
        return [("", f"{before}:"), ("equation", after)]
    return [("equation" if is_equation(line) else "", line)]


# ----- Pieces of a page -----------------------------------------------------------------------


def app_link(text: str, question: str = "", *, first: bool = False) -> str:
    """The fragment that opens a problem in the app, as js/links.js writes it."""
    parts = [f"p={quote(text, safe='')}"]
    if question:
        parts.append(f"q={quote(question, safe='')}")
    if first:
        parts.append("try=1")
    return "#" + "&".join(parts)


def solved(text: str) -> Json:
    found = api.solution(text)
    if not found["ok"]:
        raise RuntimeError(f"{text}: {found['error']}")
    return found


def blank_picture(text: str) -> str:
    """The problem without forces, and without giving away what is asked."""
    return api.frame(text, forces=False, hide=True)


def cropped(svg: str) -> str:
    """The drawing without the room it keeps for arrows and motion, to be seen at a small size."""
    points = [
        (float(x), float(y))
        for d in re.findall(r' d="([^"]*)"', svg)
        for x, y in re.findall(r"[ML](-?[\d.]+) (-?[\d.]+)", d)
    ]
    for x, y, r in re.findall(r'<circle cx="(-?[\d.]+)" cy="(-?[\d.]+)" r="([\d.]+)"', svg):
        points += [(float(x) + n * float(r), float(y) + n * float(r)) for n in (-1, 1)]
    for x, y, size, letters in re.findall(
        r'<text x="(-?[\d.]+)" y="(-?[\d.]+)"[^>]* font-size="([\d.]+)"[^>]*>([^<]*)', svg
    ):
        wide = text_width(unescape(letters), float(size), bold=True)
        points += [(float(x), float(y) - float(size)), (float(x) + wide, float(y) + 3)]
    left, top = (min(point[n] for point in points) - 8 for n in (0, 1))
    width, height = (
        max(point[n] for point in points) + 8 - low for n, low in ((0, left), (1, top))
    )
    box = f'viewBox="{left:.1f} {top:.1f} {width:.1f} {height:.1f}" width="{width:.1f}" height="{height:.1f}"'
    return re.sub(r'viewBox="[^"]*" width="[^"]*" height="[^"]*"', box, svg, count=1)


#: The smallest scale at which the letters in a drawing can still be read, as in js/picture.js.
LEAST = 0.72
#: How wide a drawing can be on a small phone.
PHONE = 300


def picture_html(svg: str) -> str:
    """The picture of a page. A wide one slides sideways on a phone instead of getting tiny."""
    width = float(re.search(r' width="([\d.]+)"', svg)[1])  # type: ignore[index]
    least = width * LEAST
    svg = svg.replace("<svg ", f'<svg style="--least-width: {least:.0f}px" ', 1)
    reach = (
        ' tabindex="0" role="group" aria-label="Picture, slides sideways on a narrow screen"'
        if least > PHONE
        else ""
    )
    return f'<figure class="pane picture"><div class="drawing"{reach}>{svg}</div></figure>'


def relation(text: str) -> str:
    """The sign between a symbol and its answer, which can also be a range."""
    if re.match(r"at (?:least|most)", text):
        return ":"
    return "from" if " to " in text else "="


def answer_line(answer: Json) -> str:
    detail = f'<span class="detail">{markup(answer["detail"])}</span>' if answer["detail"] else ""
    return (
        f'<li class="answer"><span class="value">{markup(answer["symbol"])} '
        f"{relation(answer['text'])} <strong>{markup(answer['text'])}</strong></span> {detail}"
        f'<span class="name">{markup(answer["name"])}</span></li>'
    )


def step_html(number: int, step: Json) -> str:
    lines = [
        f'<p class="{kind}">{markup(text)}</p>' if kind else f"<p>{markup(text)}</p>"
        for line in step["lines"]
        for kind, text in pieces(line)
    ]
    return (
        f'<li class="step"><h3><span class="number">{number}</span> '
        f'{markup(step["title"])}</h3><div class="lines">{"".join(lines)}</div></li>'
    )


def head(title: str, description: str, path: str, *, depth: int) -> str:
    up = "../" * depth
    url = BASE_URL + path
    return f"""<!doctype html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="theme-color" content="#000080">
<title>{escape(title)} · MechanicsCanvas</title>
<meta name="description" content="{escape(description)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="MechanicsCanvas">
<meta property="og:title" content="{escape(title)}">
<meta property="og:description" content="{escape(description)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{BASE_URL}icons/preview.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="A block on a slope joined to a hanging block, with its forces">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{up}icons/icon-192.png" type="image/png">
<link rel="apple-touch-icon" href="{up}icons/icon-180.png">
<link rel="stylesheet" href="{up}style.css">
</head>
<body>
<div class="window">
<header class="titlebar">
<img src="{up}icons/icon-192.png" width="22" height="22" alt=""><span>MechanicsCanvas</span>
</header>
<nav class="menubar" aria-label="Main">
<a href="{up}">Solve a problem</a><a href="{up}problems/">Worked examples</a>
</nav>
"""


FOOT = """<footer class="statusbar">
<span>MechanicsCanvas works in your browser. Nothing you type is sent anywhere.</span>
</footer>
</div>
</body>
</html>
"""


def problem_page(page: Page) -> str:
    found = solved(page.text)
    others = {other.slug: other for other in PAGES}
    asked = [answer for answer in found["answers"] if answer["asked"]]
    rest = [answer for answer in found["answers"] if not answer["asked"]]
    description = page.question if len(page.question) < 156 else page.question[:152] + "…"
    more = "".join(
        f'<li><a href="../{slug}/">{escape(others[slug].title)}</a></li>' for slug in page.related
    )
    table = "".join(
        f"<tr><th scope='row'>{markup(a['name'])}</th><td>{markup(a['symbol'])}&nbsp;"
        f"{relation(a['text'])}&nbsp;{markup(a['text'])}</td><td>{markup(a['detail'])}</td></tr>"
        for a in rest
    )
    values = (
        f'<section><h2>Other values</h2><table class="values"><tbody>{table}</tbody></table>'
        "</section>"
        if rest
        else ""
    )
    # The app warns about a question that it reads as something else, so that one stays here.
    reading = api.read(page.question)
    same = reading["ok"] and reading["text"].split("; find")[0] == page.text.split("; find")[0]
    question = page.question if same else ""
    changing = app_link(page.text, question)
    trying = app_link(page.text, question, first=True)
    opening = "Open in the app" if found["letters"] else "Change the numbers"
    # Its title is the headline, which can hold a formula.
    picture = picture_html(plain(found["picture"]))
    steps = "".join(step_html(n, step) for n, step in enumerate(found["steps"], start=1))
    diagrams = "".join(f'<figure class="pane">{body["svg"]}</figure>' for body in found["bodies"])
    return (
        head(page.title, description, f"problems/{page.slug}/", depth=2)
        + f"""<main class="page">
<h1>{escape(page.title)}</h1>
<section class="panel question"><h2>Question</h2><p>{markup(page.question)}</p>
<p class="actions"><a class="button primary" href="../../{trying}">Try it yourself</a>
<a class="button" href="../../{changing}">{opening}</a></p></section>
<section><h2>Answer</h2><ul class="answers">{"".join(answer_line(a) for a in asked)}</ul>
<p class="headline">{markup(found["headline"])}.</p></section>
{picture}
<section><h2>Working</h2><ol class="steps">{steps}</ol></section>
<section class="panel mistake"><h2>The usual mistake</h2><p>{markup(page.mistake)}</p></section>
<section><h2>Free-body diagrams</h2><div class="diagrams">{diagrams}</div></section>
{values}
<section><h2>More like this</h2><ul class="links">{more}<li><a href="../">All worked examples</a></li></ul></section>
</main>
"""
        + FOOT
    )


def index_page() -> str:
    items = "".join(
        f'<li><a class="card" href="{page.slug}/"><img src="{page.slug}/picture.svg" alt="" '
        f'loading="lazy"><span class="card-text"><span class="card-title">{escape(page.title)}'
        f'</span><span class="card-about">{markup(page.question)}</span></span></a></li>'
        for page in PAGES
    )
    about = (
        "Force problems solved step by step, with free-body diagrams: slopes, pulleys, friction, "
        "lifts, ropes and springs."
    )
    return (
        head("Worked force problems", about, "problems/", depth=1)
        + f"""<main class="page">
<h1>Worked force problems</h1>
<p>Each page shows the question, the picture, every step, the free-body diagrams and the usual
mistake. You can open any of them in the app and change the numbers.</p>
<ul class="cards">{items}</ul>
</main>
"""
        + FOOT
    )


def cards_html(out: Path) -> str:
    """The picture cards of the start page, by group; their pictures go into ``cards/``."""
    (out / "cards").mkdir()
    groups: dict[str, list[str]] = {}
    for number, example in enumerate(api.examples(), start=1):
        name = f"cards/{number:02}.svg"
        (out / name).write_text(cropped(blank_picture(example["text"])), encoding="utf-8")
        groups.setdefault(example["group"], []).append(
            f'<li><a class="card" href="{app_link(example["text"])}" '
            f'data-text="{escape(example["text"])}"><img src="{name}" alt="" loading="lazy">'
            f'<span class="card-text"><span class="card-title">{escape(example["title"])}</span>'
            f'<span class="card-about">{escape(example["description"])}</span></span></a></li>'
        )
    # js/topics.js shows one topic at a time; without JavaScript all of them are there.
    return "".join(
        f'<div class="topic{"" if n else " open"}"><h3>{escape(group)}</h3>'
        f'<ul class="cards">{"".join(items)}</ul></div>'
        for n, (group, items) in enumerate(groups.items())
    )


def module_links() -> str:
    """The scripts, announced at once: found one after another they cost several round trips."""
    return "\n".join(
        f'<link rel="modulepreload" href="js/{path.name}">'
        for path in sorted((WEB / "js").glob("*.js"))
    )


# ----- Files ----------------------------------------------------------------------------------


def engine_files() -> list[tuple[str, Path]]:
    package = SOURCE / "mechanicscanvas"
    files = [package / name for name in ENGINE_MODULES]
    for name in ENGINE_PACKAGES:
        files += sorted((package / name).rglob("*.py"))
    return [(path.relative_to(SOURCE).as_posix(), path) for path in files]


def write_engine_zip(target: Path) -> int:
    files = engine_files()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, path in files:
            info = zipfile.ZipInfo(name, ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
    return len(files)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch(url: str, target: Path, expected: str) -> None:
    if target.is_file() and sha256(target) == expected:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    print(f"downloading {url}")
    with urllib.request.urlopen(url, timeout=120) as response, partial.open("wb") as handle:
        shutil.copyfileobj(response, handle)
    actual = sha256(partial)
    if actual != expected:
        partial.unlink()
        raise RuntimeError(f"checksum mismatch for {url}: {actual} != {expected}")
    partial.replace(target)


def copy_pyodide(out: Path, cache: Path, lock: Json) -> None:
    target = out / "pyodide"
    target.mkdir(parents=True, exist_ok=True)
    for name, expected in lock["core"].items():
        cached = cache / lock["version"] / name
        fetch(lock["source"] + name, cached, expected)
        shutil.copy2(cached, target / name)


#: What a first visit downloads before the first solution, apart from the page itself.
NEEDED_FIRST = (
    "engine.zip",
    "pyodide/pyodide-lock.json",
    "pyodide/pyodide.asm.mjs",
    "pyodide/pyodide.asm.wasm",
    "pyodide/python_stdlib.zip",
)


def write_worker_sizes(out: Path) -> float:
    """Tell the worker how much there is to download. GitHub Pages compresses everything but
    archives, so this is what really travels. Returns the total in megabytes."""
    sizes: dict[str, tuple[int, int]] = {}
    for name in NEEDED_FIRST:
        path = out / name
        if path.is_file():
            content = path.read_bytes()
            packed = content if path.suffix == ".zip" else gzip.compress(content, 6, mtime=0)
            sizes[name] = (len(content), len(packed))
    script = out / "worker.js"
    text = script.read_text(encoding="utf-8").replace("__SIZES__", json.dumps(sizes))
    script.write_text(text, encoding="utf-8")
    return sum(packed for _, packed in sizes.values()) / 1e6


def shell_files(out: Path) -> list[str]:
    """What the service worker keeps for offline use, by the address it is asked for."""
    names = []
    for path in sorted(out.rglob("*")):
        rel = path.relative_to(out).as_posix()
        if not path.is_file() or rel in ("sw.js", "sitemap.xml", "robots.txt"):
            continue
        if not rel.startswith("pyodide/"):
            names.append(rel)
    return names


def write_service_worker(out: Path, pyodide_version: str) -> None:
    """Fill in sw.js. Its cache is named after a hash of the files, so any change reaches
    returning visitors; the Pyodide files have a cache of their own, named after the version."""
    names = shell_files(out)
    digest = hashlib.sha256()
    for rel in names:
        digest.update(rel.encode() + b"\0" + hashlib.sha256((out / rel).read_bytes()).digest())
    addresses = [re.sub(r"(^|/)index\.html$", r"\1", rel) or "./" for rel in names]
    script = out / "sw.js"
    text = script.read_text(encoding="utf-8")
    for mark, value in {
        "__VERSION__": __version__,
        "__SHELL_HASH__": digest.hexdigest()[:8],
        "__SHELL__": json.dumps(addresses, indent=2),
        "__PYODIDE_VERSION__": pyodide_version,
    }.items():
        text = text.replace(mark, value)
    script.write_text(text, encoding="utf-8")


def write_problem_pages(out: Path) -> None:
    folder = out / "problems"
    folder.mkdir()
    (folder / "index.html").write_text(index_page(), encoding="utf-8")
    for page in PAGES:
        (folder / page.slug).mkdir()
        (folder / page.slug / "index.html").write_text(problem_page(page), encoding="utf-8")
        (folder / page.slug / "picture.svg").write_text(
            cropped(blank_picture(page.text)), encoding="utf-8"
        )
    addresses = ["", "problems/", *(f"problems/{page.slug}/" for page in PAGES)]
    urls = "".join(f"  <url><loc>{BASE_URL}{path}</loc></url>\n" for path in addresses)
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n',
        encoding="utf-8",
    )
    (out / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {BASE_URL}sitemap.xml\n", encoding="utf-8"
    )


def build(out: Path, cache: Path, with_pyodide: bool) -> None:
    lock = json.loads((WEB / "pyodide.lock.json").read_text(encoding="utf-8"))
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for name in STATIC_FILES:
        shutil.copy2(WEB / name, out / name)
    shutil.copytree(WEB / "js", out / "js")
    shutil.copytree(WEB / "icons", out / "icons")
    template = Template((WEB / "index.html").read_text(encoding="utf-8"))
    (out / "index.html").write_text(
        template.substitute(
            cards=cards_html(out), base=BASE_URL, version=__version__, preload=module_links()
        ),
        encoding="utf-8",
    )
    write_problem_pages(out)
    count = write_engine_zip(out / "engine.zip")
    if with_pyodide:
        copy_pyodide(out, cache, lock)
    megabytes = write_worker_sizes(out)
    write_service_worker(out, lock["version"])
    print(f"engine.zip: {count} files; {len(PAGES)} worked examples")
    print(f"to download before the first solution: {megabytes:.1f} MB, and the page itself")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="output folder")
    parser.add_argument(
        "--pyodide-cache", type=Path, default=WEB / ".pyodide-cache", help="download cache"
    )
    parser.add_argument("--no-pyodide", action="store_true", help="skip the Pyodide files")
    args = parser.parse_args(argv)
    build(args.out.resolve(), args.pyodide_cache.resolve(), not args.no_pyodide)
    return 0


if __name__ == "__main__":
    sys.exit(main())
