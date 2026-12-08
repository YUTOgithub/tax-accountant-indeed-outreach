import random

from bs4 import BeautifulSoup

from formsales.collector import Collector, extract_emails
from formsales.config import ROOT, load_config
from formsales.fetcher import Page, RobotsDisallowed
from formsales.leads import Lead, next_batch

CFG = load_config(ROOT / "config" / "config.json")

HOME = """<html><body>
<a href="/contact/">お問い合わせ</a> <a href="/terms.html">利用規約</a>
<p>info＠tax-a.jp</p><img src="logo@2x.png"></body></html>"""
CONTACT = """<form><input name="name"><textarea name="msg"></textarea>
<div class="g-recaptcha"></div></form><a href="mailto:office@tax-a.jp">mail</a>"""
TERMS = "<p>当サイトへの営業お断り</p>"


class FakeFetcher:
    def __init__(self, pages, disallow=()):
        self.pages, self.disallow, self.got = pages, disallow, []

    def get(self, url):
        if url in self.disallow:
            raise RobotsDisallowed(url)
        self.got.append(url)
        if url in self.pages:
            return Page(url, 200, self.pages[url])
        return Page(url, 404, "")


def _collector(pages, **kw):
    return Collector(FakeFetcher(pages, **kw), CFG, sleep=lambda s: None, rng=random.Random(0))


def test_collect_extracts_contacts_and_flags():
    c = _collector({"https://tax-a.jp/": HOME, "https://tax-a.jp/contact/": CONTACT,
                    "https://tax-a.jp/terms.html": TERMS})
    r = c.collect(Lead("北海道", "A事務所", "札幌市", "https://tax-a.jp/"))
    assert r.form_url == "https://tax-a.jp/contact/"
    assert set(r.emails) == {"info@tax-a.jp", "office@tax-a.jp"}
    assert r.terms_url == "https://tax-a.jp/terms.html"
    assert r.captcha and r.refusal == "営業お断り"
    row = r.to_row("2026-12-08 21:00")
    assert row["連絡手段"] == "フォーム・メール" and row["お断り有無"].startswith("あり")


def test_robots_and_missing_url():
    c = _collector({}, disallow=("https://b.jp/",))
    assert "robots.txt" in c.collect(Lead("東京", "B", "", "https://b.jp/")).notes[0]
    r = c.collect(Lead("東京", "C", "", ""))
    assert r.method == "なし" and r.notes == ["公式URL未特定"]


def test_external_form_service_and_no_offsite_crawl():
    home = '<a href="https://docs.google.com/forms/d/x">お問い合わせフォーム</a>'
    c = _collector({"https://d.jp/": home})
    r = c.collect(Lead("大阪", "D", "", "https://d.jp/"))
    assert r.form_url.startswith("https://docs.google.com/forms")
    assert c.fetcher.got == ["https://d.jp/"]  # 外部サイトは読みに行かない


def test_email_filter():
    soup = BeautifulSoup("", "html.parser")
    assert extract_emails(soup, "a@example.com x@y.png") == []
    assert extract_emails(soup, "ok (at) z.jp") == ["ok@z.jp"]
    assert extract_emails(soup, "ok@z.jp") == ["ok@z.jp"]


def test_rotation_batch():
    leads = [Lead("北海道", f"h{i}", "", "") for i in range(12)] + [Lead("東京", "t", "", "")]
    region, batch = next_batch(leads, CFG.regions, 0, {"h0|"}, 10)
    assert region == "北海道" and len(batch) == 10 and batch[0].name == "h1"
    assert next_batch(leads, CFG.regions, 6, set(), 10)[0] == "東京"
