"""公式サイトのトップ・お問い合わせ・規約ページだけを読み、連絡先を抽出する（送信はしない）。"""
from __future__ import annotations

import random
import re
import time
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from .config import AppConfig
from .fetcher import Page, RobotsDisallowed
from .guardrails import detect_captcha, find_refusal
from .leads import Lead

CONTACT_RE = re.compile(r"問い?合わ?せ|お問合|contact|inquiry|enquiry|相談", re.I)
TERMS_RE = re.compile(r"利用規約|サイトポリシー|サイトのご利用|ご利用にあたって|免責|terms|sitepolicy|site-policy", re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
FORM_SERVICES = ("docs.google.com/forms", "forms.gle", "form.run", "formrun", "tayori.com",
                 "formzu", "formmailer", "f.msgs.jp", "ssl.form-mailer.jp", "kintoneapp.com")
BAD_EMAIL_SUFFIX = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")
IGNORE_EMAIL_DOMAINS = ("example.com", "example.jp", "sentry.io", "wixpress.com", "domain.com")


@dataclass
class ContactResult:
    lead: Lead
    emails: list[str] = field(default_factory=list)
    form_url: str = ""
    terms_url: str = ""
    refusal: str = ""
    captcha: bool = False
    notes: list[str] = field(default_factory=list)

    @property
    def method(self) -> str:
        m = [n for n, v in (("フォーム", self.form_url), ("メール", self.emails)) if v]
        return "・".join(m) if m else "なし"

    def to_row(self, fetched_at: str) -> dict:
        return {
            "会社名": self.lead.name, "所在地": self.lead.address, "公式URL": self.lead.site_url, "求人URL": self.lead.job_url,
            "メール": " ".join(self.emails), "フォームURL": self.form_url, "連絡手段": self.method,
            "お断り有無": f"あり（{self.refusal}）" if self.refusal else "なし",
            "規約ページURL": self.terms_url, "規約確認": "",
            "備考": " / ".join(self.notes), "取得日時": fetched_at,
        }


def _norm_text(text: str) -> str:
    """全角＠や（at）表記を通常の @ に寄せる。"""
    return re.sub(r"\s*(?:＠|\(at\)|\[at\]|（at）)\s*", "@", text, flags=re.I)


def extract_emails(soup: BeautifulSoup, text: str) -> list[str]:
    found: list[str] = []
    for a in soup.find_all("a", href=True):
        if a["href"].lower().startswith("mailto:"):
            found.append(a["href"][7:].split("?")[0].strip())
    found += EMAIL_RE.findall(_norm_text(text))
    out: list[str] = []
    for e in found:
        e = e.strip().strip(".").lower()
        if (not EMAIL_RE.fullmatch(e) or e.endswith(BAD_EMAIL_SUFFIX)
                or e.split("@")[1] in IGNORE_EMAIL_DOMAINS or e in out):
            continue
        out.append(e)
    return out


def _links(soup: BeautifulSoup, base: str, pattern: re.Pattern, limit: int) -> list[str]:
    urls: list[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        if pattern.search(a.get_text(" ", strip=True)) or pattern.search(href):
            u = urljoin(base, href).split("#")[0]
            if u not in urls:
                urls.append(u)
        if len(urls) >= limit:
            break
    return urls


def has_contact_form(soup: BeautifulSoup) -> bool:
    """textarea を含む form、またはフォームサービスの埋め込みがあれば問い合わせフォームとみなす。"""
    if any(f.find("textarea") for f in soup.find_all("form")):
        return True
    return any(any(s in (fr.get("src") or "") for s in FORM_SERVICES) for fr in soup.find_all("iframe"))


def _is_form_service(url: str) -> bool:
    return any(s in url for s in FORM_SERVICES)


def _same_site(a: str, b: str) -> bool:
    ha, hb = urlparse(a).netloc.lower(), urlparse(b).netloc.lower()
    return ha.removeprefix("www.") == hb.removeprefix("www.")


class Collector:
    def __init__(self, fetcher, cfg: AppConfig, sleep: Callable[[float], None] = time.sleep,
                 rng: random.Random | None = None):
        self.fetcher = fetcher
        self.cfg = cfg
        self.sleep = sleep
        self.rng = rng or random.Random()

    def _get(self, url: str) -> Page | None:
        d = self.cfg.crawl.request_delay_sec
        wait = self.rng.uniform(d.min, d.max)
        if hasattr(self.fetcher, "crawl_delay"):
            wait = max(wait, self.fetcher.crawl_delay(url))
        self.sleep(wait)
        try:
            p = self.fetcher.get(url)
        except RobotsDisallowed:
            return None
        return p if p.status and p.status < 400 else None

    def collect(self, lead: Lead) -> ContactResult:
        """StopRun（HTTPエラー率超過）は呼び出し側へ伝播する。"""
        r = ContactResult(lead=lead)
        if not lead.site_url:
            r.notes.append("公式URL未特定")
            return r
        try:
            home = self.fetcher.get(lead.site_url)
        except RobotsDisallowed:
            r.notes.append("robots.txt によりトップ取得不可")
            return r
        if home.status == 0 or home.status >= 400:
            r.notes.append(f"トップ取得失敗（HTTP {home.status}）")
            return r

        home_soup = BeautifulSoup(home.text, "html.parser")
        pages: list[tuple[Page, BeautifulSoup]] = [(home, home_soup)]

        contact_links = _links(home_soup, home.url, CONTACT_RE, self.cfg.crawl.max_contact_pages + 2)
        external_forms = [u for u in contact_links if _is_form_service(u)]
        internal = [u for u in contact_links if _same_site(u, home.url)][: self.cfg.crawl.max_contact_pages]
        for u in internal:
            p = self._get(u)
            if p:
                pages.append((p, BeautifulSoup(p.text, "html.parser")))
            else:
                r.notes.append(f"お問い合わせページ取得不可: {u}")

        terms = [u for u in _links(home_soup, home.url, TERMS_RE, 3) if _same_site(u, home.url)]
        if terms:
            r.terms_url = terms[0]
            p = self._get(terms[0])
            if p:
                pages.append((p, BeautifulSoup(p.text, "html.parser")))

        # フォーム: お問い合わせページ → トップ → 外部フォームサービス の順
        for page, soup in pages[1:] + pages[:1]:
            if page.url == r.terms_url:
                continue
            if has_contact_form(soup):
                r.form_url = page.url
                r.captcha = detect_captcha(page.text)
                break
        if not r.form_url and external_forms:
            r.form_url = external_forms[0]
            r.notes.append("外部フォームサービス")

        texts = [s.get_text(" ", strip=True) for _, s in pages]
        for (_, soup), text in zip(pages, texts):
            for e in extract_emails(soup, text):
                if e not in r.emails:
                    r.emails.append(e)
        r.emails = r.emails[:3]

        r.refusal = find_refusal(" ".join(texts), self.cfg.guardrails.skip_if_page_contains) or ""
        if r.captcha:
            r.notes.append("CAPTCHAあり")
        if not r.form_url and not r.emails:
            r.notes.append("連絡先が見つからず（電話のみ等）")
        return r
