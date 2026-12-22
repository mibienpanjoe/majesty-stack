#!/usr/bin/env python3
"""Real screens of successful apps in a domain, to design from.

  refs.py play TERM|PACKAGE...      Google Play. A term searches the store, a package id (com.example.app) is taken as is
  refs.py appstore TERM|ID...       App Store. A term searches the store and keeps the most rated apps
  refs.py web URL...                live sites, with headless Chrome at 390 and 1280 px wide

  --apps N    apps kept per search term (3)
  --shots N   screenshots kept per app (5)
  --out DIR   where the images go (.majesty/refs under the git root, ignored by git)

Each app gets a folder of numbered images, and index.md lists the app, its store numbers and its files. The images
are other people's work. Study them, never copy them into the project or commit them.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
TIMEOUT = 30
WEB_SIZES = ((390, 844), (1280, 900))
BROWSERS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept-Language": "en"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read()


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "app"


# Google Play

PACKAGE = re.compile(r"^[A-Za-z][\w]*(\.[A-Za-z_][\w]*)+$")


def play_search(html: str) -> list:
    """Package ids in the order the store ranks them."""
    return list(dict.fromkeys(re.findall(r"/store/apps/details\?id=([A-Za-z][\w.]*)", html)))


def play_details(html: str) -> dict:
    title = re.search(r"<title[^>]*>(.*?)</title>", html, re.S)
    name = re.sub(r"\s*-\s*Apps on Google Play\s*$", "", title.group(1).strip()) if title else ""
    shots = []
    for tag in re.findall(r"<img\b[^>]*>", html):
        if re.search(r'alt="Screenshot (image|\d+ of \d+)"', tag):
            src = re.search(r'\bsrc="(https://play-lh\.googleusercontent\.com/[^"=\s]+)', tag)
            if src and src.group(1) not in shots:
                shots.append(src.group(1))
    rating = re.search(r'aria-label="Rated ([\d.]+) stars', html)
    downloads = re.search(r">([\d.,]+[KMB]?\+?)</div><div[^>]*>Downloads<", html)
    reviews = re.search(r">([\d.,]+[KMB]?) reviews<", html)
    return {"name": name, "shots": [f"{s}=w720" for s in shots],
            "numbers": ", ".join(x for x in (rating and f"rated {rating.group(1)}",
                                             downloads and f"{downloads.group(1)} downloads",
                                             reviews and f"{reviews.group(1)} reviews") if x)}


def play_page(package: str):
    """The details page of a package, or None when the store has no such app."""
    url = f"https://play.google.com/store/apps/details?id={package}&hl=en"
    try:
        return url, fetch(url).decode(errors="replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def play_apps(args) -> list:
    found = []
    for item in args.items:
        # A dotted word is a package id (com.whatsapp) or a search term (chess.com). The store tells them apart.
        pages = [page for page in [play_page(item)] if page] if PACKAGE.match(item) else []
        if not pages:
            query = urllib.parse.urlencode({"q": item, "c": "apps", "hl": "en"})
            packages = play_search(fetch(f"https://play.google.com/store/search?{query}").decode(errors="replace"))
            pages = [page for page in map(play_page, packages[:args.apps]) if page]
            if not pages:
                print(f"refs: Google Play found no app for {item!r}")
        for url, html in pages:
            app = play_details(html)
            found.append({**app, "name": app["name"] or url.split("id=")[1].split("&")[0], "store": "Google Play",
                          "url": url.replace("&hl=en", ""), "ext": "png"})
    return found


# App Store

def appstore_results(data: dict, keep: int) -> list:
    """The apps with screenshots, most rated first, since many ratings is what a successful app has."""
    apps = [r for r in data.get("results") or [] if r.get("screenshotUrls") or r.get("ipadScreenshotUrls")]
    apps.sort(key=lambda r: r.get("userRatingCount") or 0, reverse=True)
    out = []
    for r in apps[:keep]:
        shots = r.get("screenshotUrls") or r.get("ipadScreenshotUrls")
        rating, count = r.get("averageUserRating"), r.get("userRatingCount") or 0
        out.append({"name": r.get("trackName") or str(r.get("trackId")), "store": "App Store",
                    "url": r.get("trackViewUrl", "").split("?")[0], "ext": "jpg",
                    "shots": [re.sub(r"/[^/]+$", "/600x0w.jpg", s) for s in shots],
                    "numbers": ", ".join(x for x in (rating and f"rated {rating:.1f}", f"{count:,} ratings") if x)})
    return out


def appstore_apps(args) -> list:
    found = []
    for item in args.items:
        if item.isdigit():
            url, keep = f"https://itunes.apple.com/lookup?id={item}&entity=software", 1
        else:
            query = urllib.parse.urlencode({"term": item, "entity": "software", "limit": 25, "country": args.country})
            url, keep = f"https://itunes.apple.com/search?{query}", args.apps
        apps = appstore_results(json.loads(fetch(url)), keep)
        if not apps:
            print(f"refs: the App Store found no app for {item!r}")
        found += apps
    return found


# Web

def find_browser():
    wanted = os.environ.get("EXCALIBUR_BROWSER")
    if wanted:
        return shutil.which(wanted) or (wanted if Path(wanted).is_file() else None)
    for name in BROWSERS:
        hit = shutil.which(name) or (name if name.startswith("/") and Path(name).is_file() else None)
        if hit:
            return hit
    return None


def web_shots(args, out: Path) -> list:
    browser = find_browser()
    if not browser:
        print("refs: no headless Chrome or Chromium here. Set EXCALIBUR_BROWSER, or open the sites with your own "
              "browser tool.")
        return []
    found = []
    for url in args.items:
        folder = out / slug(urllib.parse.urlparse(url).netloc + urllib.parse.urlparse(url).path)
        folder.mkdir(parents=True, exist_ok=True)
        files = []
        for width, height in WEB_SIZES:
            target = folder / f"{width}.png"
            with tempfile.TemporaryDirectory(prefix="refs-browser-") as profile:
                try:
                    subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                                    f"--user-data-dir={profile}", f"--window-size={width},{height}",
                                    f"--screenshot={target}", url], capture_output=True, timeout=90)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            if target.is_file() and target.stat().st_size:
                files.append(target)
        found.append({"name": url, "store": "web", "url": url, "numbers": "", "files": files})
    return found


# Output

def refs_folder(arg) -> Path:
    if arg:
        Path(arg).mkdir(parents=True, exist_ok=True)
        return Path(arg)
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    out = Path(top.stdout.strip() if top.returncode == 0 else ".") / ".majesty" / "refs"
    out.mkdir(parents=True, exist_ok=True)
    ignore = out / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n")
    return out


def save(apps: list, out: Path, shots: int) -> list:
    for app in apps:
        folder = out / slug(app["name"])
        folder.mkdir(parents=True, exist_ok=True)
        app["files"] = []
        for n, url in enumerate(app["shots"][:shots], 1):
            target = folder / f"{n:02}.{app['ext']}"
            try:
                target.write_bytes(fetch(url))
                app["files"].append(target)
            except OSError as e:
                print(f"refs: could not fetch a screenshot of {app['name']} ({e})")
    return apps


def report(apps: list, out: Path) -> None:
    if not apps:
        return
    lines = []
    for app in apps:
        head = f"- {app['name']} ({app['store']}{', ' + app['numbers'] if app['numbers'] else ''}) {app['url']}"
        lines.append(head)
        lines += [f"  - {f}" for f in app["files"]]
        print(head)
        if not app["files"]:
            print("  no screenshot saved")
        for f in app["files"]:
            print(f"  {f}")
    with open(out / "index.md", "a") as index:
        index.write("\n".join(lines) + "\n")
    if any(app["files"] for app in apps):
        print("refs: open every image now. Note what each app does well for this domain (navigation, the core screen, "
              "density, colour, icons, motion) and what yours does differently. Never copy them into the project.")
    if any(app["store"] == "web" for app in apps):
        print("refs: a site that shows a security check or a cookie wall gave no reference. Open it with your browser "
              "tool instead, or use the store screenshots of its app.")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="refs.py", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("source", choices=("play", "appstore", "web"))
    parser.add_argument("items", nargs="+")
    parser.add_argument("--apps", type=int, default=3)
    parser.add_argument("--shots", type=int, default=5)
    parser.add_argument("--country", default="us")
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    out = refs_folder(args.out)
    try:
        if args.source == "web":
            apps = web_shots(args, out)
        else:
            apps = save(play_apps(args) if args.source == "play" else appstore_apps(args), out, args.shots)
    except (OSError, ValueError) as e:
        print(f"refs: the store could not be read ({e}). Without the network, say the references come from memory.")
        return 1
    report(apps, out)
    return 0 if any(app["files"] for app in apps) else 1


if __name__ == "__main__":
    sys.exit(main())
