import json
import sys
import time
from email.utils import formatdate
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from collect import collect  # noqa: E402
from make_post import issue_body  # noqa: E402
from publish import parse_issue  # noqa: E402
from write import parse  # noqa: E402

SAMPLE = json.loads((ROOT / "sample_post.json").read_text(encoding="utf-8"))


def test_issue_roundtrip_keeps_edited_caption():
    body = issue_body(SAMPLE, "posts/2026-11-07", "me/repo")
    assert "raw.githubusercontent.com/me/repo/main/posts/2026-11-07/5.jpg" in body
    body = body.replace(SAMPLE["caption"], "고친 캡션")
    post_dir, caption = parse_issue(body)
    assert post_dir == "posts/2026-11-07"
    assert caption.startswith("고친 캡션") and "#HBM" in caption


def test_issue_rejects_bad_path_and_missing_markers():
    with pytest.raises(ValueError):
        parse_issue("<!-- post: ../secret -->\n<!-- caption -->x<!-- /caption -->")
    with pytest.raises(ValueError):
        parse_issue("캡션 표시를 지운 본문")


def test_parse_ai_output():
    text = "설명...\n" + json.dumps(SAMPLE, ensure_ascii=False)
    assert parse(text)["category"] == "반도체"
    with pytest.raises(ValueError):
        parse(json.dumps({**SAMPLE, "category": "경제"}))
    with pytest.raises(ValueError):
        parse(json.dumps({**SAMPLE, "cards": SAMPLE["cards"] * 3}))  # 15장 > 10장


def test_collect_filters_old_items(tmp_path):
    def item(title, ago_h):
        return f"<item><title>{title}</title><link>https://ex.com/{title}</link><description>&lt;p&gt;본문&lt;/p&gt;</description><pubDate>{formatdate(time.time() - ago_h * 3600)}</pubDate></item>"
    rss = tmp_path / "feed.xml"
    rss.write_text(f"<rss version='2.0'><channel><title>테스트</title>{item('new', 1)}{item('old', 100)}</channel></rss>", encoding="utf-8")
    feeds = tmp_path / "feeds.txt"
    feeds.write_text(f"# 주석\n{rss}\n", encoding="utf-8")
    arts = collect(feeds_file=feeds)
    assert [a["title"] for a in arts] == ["new"]
    assert arts[0]["summary"] == "본문" and arts[0]["source"] == "테스트"


def test_publish_calls_api_in_order(monkeypatch):
    import publish
    calls = []

    def fake_call(method, path, **params):
        calls.append((method, path, params))
        return {"status_code": "FINISHED"} if method == "GET" else {"id": f"id{len(calls)}"}

    monkeypatch.setattr(publish, "call", fake_call)
    monkeypatch.setenv("GITHUB_REPOSITORY", "me/repo")
    monkeypatch.setenv("IG_USER_ID", "42")
    monkeypatch.setattr(publish, "ROOT", ROOT)
    body = issue_body(SAMPLE, "posts/sample-test", "me/repo")
    (ROOT / "posts/sample-test").mkdir(parents=True, exist_ok=True)
    (ROOT / "posts/sample-test/post.json").write_text(json.dumps(SAMPLE, ensure_ascii=False), encoding="utf-8")
    try:
        publish.publish(body)
    finally:
        import shutil
        shutil.rmtree(ROOT / "posts/sample-test")
    posts = [c for c in calls if c[0] == "POST"]
    assert len(posts) == 5 + 2  # 이미지 5장 + 캐러셀 + 게시
    assert posts[5][2]["media_type"] == "CAROUSEL" and posts[5][2]["caption"].startswith("AI 반도체")
    assert posts[-1][1] == "42/media_publish"


def _ai_reply(content):
    class R:
        status_code = 200
        text = ""
        def json(self):
            return {"choices": [{"message": {"content": content}}]}
    return R()


def test_write_picks_then_reads_article(monkeypatch):
    import write as w

    page = "<html><nav><p>메뉴 메뉴 메뉴 메뉴 메뉴 메뉴 메뉴 메뉴 메뉴 메뉴 메뉴</p></nav>" \
           "<p>미국 하원이 반도체 수출통제 법안을 찬성 다수로 가결했다고 블룸버그가 전했다.</p><p>짧음</p></html>"

    class Page:
        text, encoding, apparent_encoding = page, "utf-8", "utf-8"
        def raise_for_status(self):
            pass

    prompts = []
    replies = [_ai_reply('{"pick": [1], "reason": "최신"}'), _ai_reply(json.dumps(SAMPLE, ensure_ascii=False))]
    monkeypatch.setenv("GEMINI_API_KEY", "t")
    monkeypatch.setattr(w.requests, "get", lambda url, **kw: Page())
    monkeypatch.setattr(w.requests, "post", lambda url, **kw: prompts.append(kw["json"]["messages"][0]["content"]) or replies.pop(0))
    arts = [{"source": "s", "title": f"기사{i}", "url": f"u{i}", "summary": "요약", "published": f"2026-12-22 0{i}:00"} for i in range(3)]
    post = w.write(arts)
    assert post["category"] == "반도체"
    assert "0. (2026-12-22 02:00)" in prompts[0]           # 최신 기사가 맨 앞
    assert "기사1" in prompts[1] and "가결했다" in prompts[1]  # 고른 기사의 본문으로 작성
    assert "메뉴" not in prompts[1]                         # nav 영역은 빠짐


def test_parse_fixes_number_card_and_lints():
    import write as w
    bad = json.loads(json.dumps(SAMPLE))
    bad["cards"][2]["number"] = "1"
    bad["cards"][1]["body"] = "역대급 규제가 통과되었습니다."
    post = w.parse(json.dumps(bad, ensure_ascii=False))
    assert post["cards"][2]["type"] == "text" and "number" not in post["cards"][2]
    assert any("니다" in x for x in post["warnings"]) and any("역대급" in x for x in post["warnings"])
    assert any("checks" in x for x in post["warnings"])
    assert "자동 점검" in issue_body(post, "posts/x", "me/repo")


def test_write_reports_non_json_response(monkeypatch):
    import write as w

    class Bad:
        status_code, url, history, text = 200, "https://x", [], "<html>login</html>"
        def json(self):
            raise ValueError("no json")

    monkeypatch.setenv("GEMINI_API_KEY", "t")
    monkeypatch.setattr(w.requests, "post", lambda url, **kw: Bad())
    with pytest.raises(RuntimeError, match="<html>login"):
        w.ask("질문")


def test_write_retries_then_falls_back(monkeypatch):
    import write as w

    class R:
        def __init__(self, code, body):
            self.status_code, self._body, self.text = code, body, json.dumps(body)
        def json(self):
            return self._body

    ok = {"choices": [{"message": {"content": json.dumps(SAMPLE, ensure_ascii=False)}}]}
    replies = [R(503, [{"error": {"code": 503}}])] * 3 + [R(200, ok)]
    models = []
    monkeypatch.setenv("GEMINI_API_KEY", "t")
    monkeypatch.setattr(w.time, "sleep", lambda s: None)
    monkeypatch.setattr(w.requests, "post", lambda url, **kw: models.append(kw["json"]["model"]) or replies.pop(0))
    assert w.parse(w.ask("질문"))["category"] == "반도체"
    assert models == [w.MODEL] * 3 + [w.FALLBACK_MODEL]


def test_parse_accepts_body_as_list():
    import write as w
    bad = json.loads(json.dumps(SAMPLE))
    bad["cards"][1]["body"] = ["첫 문장이에요.", "둘째 문장이에요."]
    post = w.parse(json.dumps(bad, ensure_ascii=False))
    assert post["cards"][1]["body"] == "첫 문장이에요.\n둘째 문장이에요."


def test_hashtags_capped_at_five():
    import write as w
    many = json.loads(json.dumps(SAMPLE))
    many["hashtags"] = ["#반도체", "HBM", "AI 반도체", "IT뉴스", "카드뉴스", "취준"]
    post = w.parse(json.dumps(many, ensure_ascii=False))
    assert post["hashtags"] == ["3분테크", "반도체", "HBM", "AI반도체", "IT뉴스"]
    body = issue_body({**SAMPLE, "hashtags": [f"t{i}" for i in range(8)]}, "posts/x", "me/repo")
    _, caption = parse_issue(body)
    assert caption.count("#") == 5 and "#t4" in caption and "#t5" not in caption


def test_prompts_carry_category_guide(monkeypatch):
    import write as w
    monkeypatch.setattr(w, "article_text", lambda url: "본문")
    prompts = []
    replies = [_ai_reply('{"pick": [0]}'), _ai_reply(json.dumps(SAMPLE, ensure_ascii=False))]
    monkeypatch.setattr(w, "ask", lambda p: prompts.append(p) or replies.pop(0).json()["choices"][0]["message"]["content"])
    w.write([{"source": "s", "title": "t", "url": "u", "summary": "x", "published": "2026-12-31 09:00"}])
    assert "분야 기준" in prompts[0] and "보안" in prompts[0] and "{category_rule}" not in prompts[0]
    assert "분야 기준" in prompts[1] and prompts[1].rstrip().endswith("본문")
