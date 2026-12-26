import tempfile
import unittest
from pathlib import Path

from update_repository_card import update_card


ZERO_CARD = b"""<svg xmlns="http://www.w3.org/2000/svg">
  <foreignObject>
    <div xmlns="http://www.w3.org/1999/xhtml">
      <h2 class="field">66 Repositories (including 8 forks)</h2>
      <div class="field"><svg width="16"/>0 Releases</div>
      <div class="field">0 Packages</div>
      <div class="field">948 MB used</div>
      <div class="field">0 Sponsors</div>
      <div class="field">0 Stargazers</div>
      <div class="field">0 Forkers</div>
      <div class="field">0 Watchers</div>
    </div>
  </foreignObject>
</svg>"""


class RepositoryCardTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.rendered = Path(directory.name) / "rendered.svg"
        self.published = Path(directory.name) / "published.svg"
        self.published.write_bytes(b"previous card")

    def test_zero_details_keep_previous_card_despite_storage_and_header(self):
        self.rendered.write_bytes(ZERO_CARD)
        update_card(self.rendered, self.published)
        self.assertEqual(self.published.read_bytes(), b"previous card")

    def test_packages_and_sponsors_do_not_prove_repositories_loaded(self):
        for field in (b"Packages", b"Sponsors"):
            with self.subTest(field=field):
                self.rendered.write_bytes(ZERO_CARD.replace(b"0 " + field, b"2 " + field))
                update_card(self.rendered, self.published)
                self.assertEqual(self.published.read_bytes(), b"previous card")

    def test_invalid_repository_total_keeps_previous_even_with_details(self):
        card = ZERO_CARD.replace(b"0 Watchers", b"36 Watchers")
        for title in (b"", b"0 Repositories", b"66 Projects"):
            with self.subTest(title=title):
                self.rendered.write_bytes(card.replace(b"66 Repositories (including 8 forks)", title))
                update_card(self.rendered, self.published)
                self.assertEqual(self.published.read_bytes(), b"previous card")

    def test_one_nonzero_repository_counter_is_enough(self):
        card = ZERO_CARD.replace(b"0 Releases", b"1 Release")
        self.rendered.write_bytes(card)
        update_card(self.rendered, self.published)
        self.assertEqual(self.published.read_bytes(), card)

    def test_missing_malformed_or_incomplete_card_is_skipped(self):
        incomplete = ZERO_CARD.replace(b"0 Watchers", b"").replace(b"0 Forkers", b"9 Forkers")
        for name, card in (("missing", None), ("malformed", b"<svg>"), ("incomplete", incomplete)):
            with self.subTest(name=name):
                rendered = self.rendered.with_name(name + ".svg")
                if card is not None:
                    rendered.write_bytes(card)
                update_card(rendered, self.published)
                self.assertEqual(self.published.read_bytes(), b"previous card")


if __name__ == "__main__":
    unittest.main()
