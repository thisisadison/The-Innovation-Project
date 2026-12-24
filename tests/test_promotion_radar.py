"""Tests for Promotion Radar & Platforms (Altmetric live mentions + RSS headline matcher)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.deps import get_db_path
from backend.db.database import get_connection, init_db
from backend.main import create_app
from backend.services.promotion.altmetric import parse_explorer_mention
from backend.services.promotion.radar import (
    get_radar_payload,
    match_headlines_to_catalog,
    parse_rss_xml,
)


def test_parse_explorer_mention_tweet_and_news():
    tweet = parse_explorer_mention(
        {
            "id": "898330471",
            "attributes": {
                "external-id": "twitter.2134799232456626295",
                "posted-on": "2026-12-20 23:52:54 UTC",
                "post-type": "tweet",
                "sentiment-analysis": [{"sentiment": "Strong positive"}],
            },
            "relationships": {
                "research-outputs": [{"data": {"id": 194453548}}],
            },
        }
    )
    assert tweet is not None
    assert tweet["category"] == "x"
    assert tweet["altmetric_id"] == 194453548
    assert tweet["url"] == "https://x.com/i/web/status/2134799232456626295"
    assert tweet["sentiment"] == "Strong positive"

    news = parse_explorer_mention(
        {
            "id": "999",
            "attributes": {
                "title": "New battery breakthrough",
                "summary": "<p>Researchers unveil <b>solid-state</b> cell.</p>",
                "url": "https://phys.org/news/123.html",
                "posted-on": "2026-12-19 10:00:00 UTC",
                "post-type": "msm",
            },
            "relationships": {
                "author": {"data": {"id": "msm:phys"}},
                "research-outputs": [{"data": {"id": 42}}],
            },
        },
        profiles={"msm:phys": "Phys.org"},
    )
    assert news is not None
    assert news["category"] == "news"
    assert news["author_name"] == "Phys.org"
    assert news["summary"] == "Researchers unveil solid-state cell."


def test_parse_rss_xml_supports_rss2_and_rdf():
    rss2 = """<?xml version="1.0" encoding="utf-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>Roman Space Telescope sends first sharp cosmic images</title>
        <link>https://phys.org/news/roman.html</link>
        <description><![CDATA[<p>Sharp infrared view of galaxies.</p>]]></description>
        <pubDate>Sun, 20 Dec 2026 12:00:00 GMT</pubDate>
      </item>
    </channel></rss>"""
    parsed = parse_rss_xml(rss2, source_key="phys_org", source_name="Phys.org")
    assert len(parsed) == 1
    assert parsed[0]["url"] == "https://phys.org/news/roman.html"
    assert "2026-12-20" in parsed[0]["published_at"]

    rdf = """<?xml version="1.0" encoding="utf-8"?>
    <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
             xmlns="http://purl.org/rss/1.0/"
             xmlns:dc="http://purl.org/dc/elements/1.1/">
      <item>
        <title>CRISPR therapy restores vision in retinal degeneration</title>
        <link>https://www.nature.com/articles/d41586-026-00001</link>
        <dc:date>2026-12-19T08:30:00Z</dc:date>
      </item>
      <item>
        <title>Author Correction: Something unrelated</title>
        <link>https://www.nature.com/articles/s41586-026-00002</link>
        <dc:date>2026-12-19T08:30:00Z</dc:date>
      </item>
    </rdf:RDF>"""
    parsed_rdf = parse_rss_xml(rdf, source_key="nature", source_name="Nature")
    assert len(parsed_rdf) == 1
    assert "CRISPR" in parsed_rdf[0]["title"]


def test_headline_matcher_keeps_specific_hits_and_rejects_generic_noise():
    papers = [
        {
            "doi": "10.1016/j.xinn.2026.100001",
            "title": "Roman Space Telescope begins journey to L2 for dark energy mapping",
            "journal_code": "TIIS",
            "is_flagship": 0,
            "issue_date": "2026-10-01",
            "cited_by_count": 5,
            "wechat_status": "not_promoted",
            "primary_topic_name": "Astronomy and Astrophysics",
        },
        {
            "doi": "10.1016/j.xinn.2026.100002",
            "title": "Launching The Innovation Physics: A trusted platform for discoveries",
            "journal_code": "TIP",
            "is_flagship": 0,
            "issue_date": "2026-09-01",
            "cited_by_count": 1,
            "wechat_status": "promoted",
            "primary_topic_name": "Physics",
        },
        # Add 28 filler papers so IDF matches realistic corpus specificity
        *[
            {
                "doi": f"10.1016/j.xinn.2026.{2000 + i}",
                "title": f"Unrelated catalysis study {i} with graphene electrode",
                "journal_code": "XINN",
                "is_flagship": 1,
                "issue_date": "2026-05-01",
                "cited_by_count": 2,
                "wechat_status": "promoted",
                "primary_topic_name": "Electrochemistry",
            }
            for i in range(28)
        ],
    ]
    headlines = [
        {
            "source_key": "phys_org",
            "source_name": "Phys.org",
            "title": "First images from Roman Space Telescope foretell bright future",
            "summary": "Astronomers celebrate the infrared observatory.",
            "url": "https://phys.org/news/roman",
            "published_at": "2026-12-20 12:00:00",
        },
        {
            "source_key": "phys_org",
            "source_name": "Phys.org",
            "title": "A Dutch train platform reveals the physics of waiting",
            "summary": "Commuters cluster near station entrances.",
            "url": "https://phys.org/news/train",
            "published_at": "2026-12-20 11:00:00",
        },
    ]
    matched = match_headlines_to_catalog(headlines, papers)
    assert len(matched) == 1
    assert matched[0]["url"] == "https://phys.org/news/roman"
    assert matched[0]["papers"][0]["journal_code"] == "TIIS"


def test_radar_api_endpoint_filters_and_kpis(tmp_path: Path):
    db_path = tmp_path / "radar.db"
    init_db(db_path)
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    with get_connection(db_path) as conn:
        jid = conn.execute(
            "INSERT INTO journals (name, short_code, is_flagship) VALUES ('The Innovation', 'XINN', 1)"
        ).lastrowid
        conn.execute(
            """
            INSERT INTO publications (
                journal_id, journal_name, journal_code, sheet_row, volume, issue, issue_date,
                title_raw, title, doi, category, macro_category, wechat_status, is_planned
            )
            VALUES (?, 'The Innovation', 'XINN', 1, 7, 1, '2026-06-01',
                    'Solid-state perovskite battery breakthroughs', 'Solid-state perovskite battery breakthroughs',
                    '10.1016/j.xinn.2026.1', 'Article', 'Original Research', 'not_promoted', 0)
            """,
            (jid,),
        )
        conn.execute(
            "INSERT INTO promo_altmetric (doi, status, altmetric_id, score) VALUES ('10.1016/j.xinn.2026.1', 'ok', 555, 12.0)"
        )
        conn.execute(
            """
            INSERT INTO promo_live_mentions (mention_id, altmetric_id, doi, post_type, category, posted_on, title, url)
            VALUES ('m1', 555, '10.1016/j.xinn.2026.1', 'msm', 'news', ?, 'Major battery coverage', 'https://news.example/1')
            """,
            (now_str,),
        )
        conn.execute(
            """
            INSERT INTO promo_live_mentions (mention_id, altmetric_id, doi, post_type, category, posted_on, url)
            VALUES ('m2', 555, '10.1016/j.xinn.2026.1', 'tweet', 'x', ?, 'https://x.com/i/web/status/123')
            """,
            (now_str,),
        )
        # 10 days old: outside 7d, inside 30d
        conn.execute(
            """
            INSERT INTO promo_live_mentions (mention_id, altmetric_id, doi, post_type, category, posted_on, url)
            VALUES ('m3', 555, '10.1016/j.xinn.2026.1', 'blog', 'social', ?, 'https://blog.example/3')
            """,
            ((datetime.now(timezone.utc) - timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S"),),
        )
        conn.commit()

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_path
    client = TestClient(app)

    r_all = client.get("/api/promotion/radar?days=7&category=all")
    assert r_all.status_code == 200
    d = r_all.json()
    assert d["kpis"]["mentions_7d"] == 2
    assert d["kpis"]["news_policy_7d"] == 1
    assert d["kpis"]["buzzing_unpromoted_7d"] == 1
    assert d["mentions"]["total"] == 2
    # The cards follow the window picked on the page
    assert (d["kpis"]["window_days"], d["kpis"]["mentions_window"], d["kpis"]["news_policy_window"]) == (7, 2, 1)
    k30 = client.get("/api/promotion/radar?days=30&category=all").json()["kpis"]
    assert (k30["window_days"], k30["mentions_window"], k30["news_policy_window"], k30["buzzing_unpromoted_window"]) == (30, 3, 2, 1)
    assert k30["mentions_7d"] == 2  # the fixed counts used in the first card's second line stay as they were

    r_news = client.get("/api/promotion/radar?days=7&category=news")
    assert r_news.status_code == 200
    assert r_news.json()["mentions"]["total"] == 1
    assert r_news.json()["mentions"]["items"][0]["post_type"] == "msm"
