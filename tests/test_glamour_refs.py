import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("refs", REPO / "skills" / "glamour" / "scripts" / "refs.py")
refs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refs)

SHOT = "https://play-lh.googleusercontent.com/AbC_d-1"
PLAY_PAGE = (
    "<html><title>Crunchyroll: Anime Streaming - Apps on Google Play</title>"
    '<div aria-label="Rated 4.6 stars out of five stars"></div>'
    '<div class="a">4.54M reviews</div>'
    '<div class="ClM7O">100M+</div><div class="g1rdde">Downloads</div>'
    f'<img src="{SHOT}=w526-h296" srcset="{SHOT}=w1052-h592 2x" class="T75of" alt="Screenshot 1 of 9" />'
    f'<img src="{SHOT}=w526-h296" alt="Screenshot 1 of 9" />'  # the same image twice is kept once
    '<img src="https://play-lh.googleusercontent.com/Icon=s64" alt="Icon image" />'
    '<img src="https://play-lh.googleusercontent.com/Two=w526-h296" alt="Screenshot 2 of 9" />'
    "</html>")
SEARCH_PAGE = ('<a href="/store/apps/details?id=com.crunchyroll.crunchyroid">x</a>'
               '<a href="/store/apps/details?id=com.crunchyroll.crunchyroid">y</a>'
               '<a href="/store/apps/details?id=io.kibo.clarity">z</a>'
               '<a href="/store/apps/details?id=com.third.app">w</a>')
ITUNES = {"results": [
    {"trackName": "Few", "userRatingCount": 12, "averageUserRating": 4.9, "trackViewUrl": "https://apps.apple.com/a?x=1",
     "screenshotUrls": ["https://is1-ssl.mzstatic.com/image/thumb/a/b.png/392x696bb.png"]},
    {"trackName": "No pictures", "userRatingCount": 999999, "screenshotUrls": []},
    {"trackName": "Many", "userRatingCount": 177176, "averageUserRating": 4.76579,
     "trackViewUrl": "https://apps.apple.com/b", "screenshotUrls": [], "ipadScreenshotUrls": [
         "https://is1-ssl.mzstatic.com/image/thumb/c/d.jpg/552x414bb.jpg"]},
]}


class ParseTest(unittest.TestCase):
    def test_a_play_page_gives_its_name_numbers_and_full_size_screenshots(self):
        app = refs.play_details(PLAY_PAGE)
        self.assertEqual(app["name"], "Crunchyroll: Anime Streaming")
        self.assertEqual(app["shots"], [f"{SHOT}=w720", "https://play-lh.googleusercontent.com/Two=w720"])
        self.assertEqual(app["numbers"], "rated 4.6, 100M+ downloads, 4.54M reviews")

    def test_a_play_search_keeps_the_store_order_once_each(self):
        self.assertEqual(refs.play_search(SEARCH_PAGE), ["com.crunchyroll.crunchyroid", "io.kibo.clarity", "com.third.app"])

    def test_the_app_store_keeps_the_most_rated_apps_that_have_screenshots(self):
        apps = refs.appstore_results(ITUNES, 2)
        self.assertEqual([a["name"] for a in apps], ["Many", "Few"])
        self.assertEqual(apps[0]["numbers"], "rated 4.8, 177,176 ratings")
        self.assertEqual(apps[0]["shots"], ["https://is1-ssl.mzstatic.com/image/thumb/c/d.jpg/600x0w.jpg"])
        self.assertEqual(apps[1]["url"], "https://apps.apple.com/a")

    def test_package_ids_and_terms_are_told_apart(self):
        self.assertTrue(refs.PACKAGE.match("com.instagram.android"))
        self.assertFalse(refs.PACKAGE.match("anime streaming"))
        self.assertFalse(refs.PACKAGE.match("chat"))


class RunTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.out = Path(self._tmp.name) / "refs"
        self.asked = []
        self._fetch = refs.fetch

        def fake(url):
            self.asked.append(url)
            if "/store/search" in url:
                return SEARCH_PAGE.encode()
            if "details?id=" in url:
                return PLAY_PAGE.encode()
            if "itunes.apple.com" in url:
                return json.dumps(ITUNES).encode()
            return b"\x89PNG image"
        refs.fetch = fake

    def tearDown(self):
        refs.fetch = self._fetch
        self._tmp.cleanup()

    def run_refs(self, *argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = refs.main([*argv, "--out", str(self.out)])
        return code, buf.getvalue()

    def test_a_term_saves_the_top_apps_screenshots_and_an_index(self):
        code, out = self.run_refs("play", "anime streaming", "--apps", "2", "--shots", "1")
        self.assertEqual(code, 0, out)
        self.assertIn("q=anime+streaming", self.asked[0])
        self.assertEqual(sum("details?id=" in u for u in self.asked), 2)
        saved = sorted(p.relative_to(self.out).as_posix() for p in self.out.rglob("*.png"))
        self.assertEqual(saved, ["crunchyroll-anime-streaming/01.png"])  # both pages share one name in the fake
        self.assertIn("100M+ downloads", (self.out / "index.md").read_text())
        self.assertIn("open every image now", out)
        self.assertIn("Never copy them", out)

    def test_a_package_id_skips_the_search(self):
        code, _ = self.run_refs("play", "com.crunchyroll.crunchyroid")
        self.assertEqual(code, 0)
        self.assertFalse([u for u in self.asked if "/store/search" in u])

    def test_a_dotted_term_the_store_does_not_know_as_a_package_is_searched(self):
        fake = refs.fetch

        def unknown(url):
            if "details?id=chess.com" in url:
                raise refs.urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            return fake(url)
        refs.fetch = unknown
        code, out = self.run_refs("play", "chess.com", "--apps", "1")
        self.assertEqual(code, 0, out)
        self.assertIn("q=chess.com", " ".join(self.asked))
        self.assertIn("Crunchyroll", out)

    def test_the_app_store_by_term(self):
        code, out = self.run_refs("appstore", "video downloader", "--apps", "1")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.out / "many" / "01.jpg").is_file())
        self.assertNotIn("Few", out)

    def test_no_network_says_the_references_come_from_memory(self):
        def offline(url):
            raise OSError("no route to host")
        refs.fetch = offline
        code, out = self.run_refs("play", "chat")
        self.assertEqual(code, 1)
        self.assertIn("come from memory", out)

    def test_the_default_folder_ignores_itself_in_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            here = os.getcwd()
            os.chdir(tmp)
            try:
                folder = refs.refs_folder(None)
            finally:
                os.chdir(here)
            self.assertEqual(folder.resolve(), (Path(tmp) / ".majesty" / "refs").resolve())
            (folder / "a.png").write_bytes(b"x")
            status = subprocess.run(["git", "-C", tmp, "status", "--porcelain"], capture_output=True, text=True).stdout
            self.assertEqual(status, "")

    def test_web_without_a_browser_says_so(self):
        os.environ["EXCALIBUR_BROWSER"] = str(Path(self._tmp.name) / "no-browser")
        try:
            code, out = self.run_refs("web", "https://example.com")
        finally:
            del os.environ["EXCALIBUR_BROWSER"]
        self.assertEqual(code, 1)
        self.assertIn("no headless Chrome", out)


if __name__ == "__main__":
    unittest.main()
