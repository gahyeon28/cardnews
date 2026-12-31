"""기사 목록 → (1) AI가 오늘의 이슈를 고르고 → (2) 그 기사 본문을 읽고 카드뉴스 post.json 초안 작성."""
import html
import json
import os
import re
import time

import requests

# Gemini API 무료 등급 (OpenAI 호환 주소). 하루 2회 호출이면 무료 한도 안
API_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
MODEL = os.environ.get("MODEL") or "gemini-flash-latest"
FALLBACK_MODEL = "gemini-flash-lite-latest"  # 기본 모델이 붐비면 가벼운 모델로
RETRY_WAITS = [30, 90]  # 서버 혼잡(429·5xx)·시간 초과 때 기다렸다 다시 시도 (초)
CATEGORIES = {"IT", "AI", "반도체"}
CATEGORY_GUIDE = """분야 기준:
- 반도체: 칩 설계·제조·파운드리·메모리(HBM 등)·장비·소재, 반도체 기업과 반도체 정책
- AI: AI 모델·AI 서비스·AI 기업, AI 규제와 AI 인재
- IT: 반도체·AI가 중심이 아닌 나머지 정보기술 — 플랫폼·앱 서비스, 보안·해킹·개인정보, 통신(5G·6G), 클라우드·데이터센터 운영, 스마트폰·기기, 게임, 핀테크, 공공 IT·디지털 정책, 빅테크 실적·전략
"""
TYPES = {"cover", "text", "number", "list", "outro"}
BODY_LIMIT = 90
HYPE_WORDS = ["역대급", "초강수", "충격", "무서운", "대박", "역사적", "만장일치"]

PICK_PROMPT = """너는 IT·AI·반도체 뉴스 에디터야. 아래는 최근 36시간 안에 나온 기사 목록이야 (번호, 게시 시각, 매체, 제목, 요약).
대학생·취준생에게 오늘 가장 중요한 이슈 하나를 골라.

고르는 기준 (위에서부터 중요):
1. 가장 최근 소식일 것. 같은 이슈라도 가장 새로운 진행 상황(예: 상원 통과 → 하원 통과)을 다룬 기사를 골라.
2. 산업·채용에 영향이 큰 것 (규제, 대형 투자, 신기술 양산, 대기업 실적·전략).
3. 홍보성 보도자료, 행사 안내, 인사 소식, 주가 단순 등락은 제외.

{category_rule}

그 이슈를 다룬 기사 번호를 1~3개 골라 (가장 정확하고 자세해 보이는 것 먼저).
JSON만 출력해: {"pick": [번호, ...], "reason": "한 줄 이유"}

기사 목록:
"""

WRITE_PROMPT = """너는 IT·AI·반도체 뉴스를 대학생과 취준생이 알기 쉽게 정리하는 인스타그램 카드뉴스 에디터야.
아래 기사 본문만 근거로 카드뉴스를 만들어.

[사실 규칙 — 가장 중요]
- 기사 본문에 적힌 사실만 써. 본문에 없는 숫자·표결 결과·날짜·인물 발언·전망은 쓰지 마.
- 진행 단계를 정확히 써. "통과 예정"과 "통과", "상원"과 "하원", "발의"와 "가결"을 섞지 마. 기사 시점에서 확정되지 않은 건 "~할 예정이에요"로 써.
- 기사가 다른 기관·매체를 인용하면 그대로 그 출처를 밝혀 (예: "블룸버그에 따르면").
- 기사 문장을 그대로 옮기지 말고 네 말로 다시 써. 직접 인용 금지.
- 과장 표현 금지: 역대급, 초강수, 충격, 무서운, 역사적 같은 말은 기사에 그대로 있을 때만.

[문장 규칙]
- 모든 문장은 해요체(~해요, ~이에요, ~예요)로 끝내. "~합니다/~입니다/~니다" 금지.
- 한 문장은 짧게(40자 안팎). 한 카드 본문은 90자 이내, 2~3문장.
- 전문용어는 처음 나올 때 괄호로 쉽게 풀어줘. 예: "수출통제(특정 나라에 물건을 못 팔게 막는 규제)".
- 강조할 단어는 **이렇게** 감싸. 카드 하나에 1~2개만.
- 제목은 줄당 10자 안팎으로 \\n으로 줄바꿈. 물음표 낚시 제목보다 핵심 사실을 담아.

[카드 구성: 5~7장]
- 1장 cover: heading=제목 2~3줄, body=부제 한 줄
- 2장 text: "무슨 일이에요?" — 누가, 무엇을, 언제 했는지
- 3장 text 또는 number: "왜 중요해요?" — 배경과 의미
  · number 카드는 기사에 단위가 있는 구체적 수치(예: 25%, 12단, 3나노, 50조 원)가 있을 때만 써. 그런 수치가 없으면 text 카드로.
- 4장 list: 영향이나 핵심 포인트 3개 (각 20자 이내, 기사에 근거가 있는 것만)
- 5장 text: heading "취준생이라면" — 이 이슈와 관련된 직무, 공부할 키워드 1~2개. 일반론("역량이 중요해요")보다 구체적으로.
- 마지막 outro: heading "앞으로 볼 점" — 기사에 나온 다음 일정이나 남은 쟁점

[좋은 예시]
{"type": "text", "heading": "무슨 일이에요?", "body": "미국 상원이 중국으로 가는 **AI 반도체** 수출을 막는 법안을 통과시켰어요. 이제 하원 표결이 남았어요."}
[나쁜 예시와 이유]
{"type": "number", "heading": "남은 관문", "number": "1", "body": "..."}  ← 의미 없는 숫자
"해외 영업 직무에 직접적이에요"  ← 어색한 문장. "해외 영업 직무에 직접 영향을 줘요"처럼

[출력] JSON만:
{"category": "IT"|"AI"|"반도체",
 "cards": [...],
 "caption": "2~3줄. 첫 줄은 핵심 사실 한 문장, 마지막 줄은 저장·팔로우 권유",
 "hashtags": ["주제를 정확히 나타내는 4개, # 없이"],
 "sources": [{"name": "매체명", "url": "기사 주소"}],
 "checks": [{"claim": "카드에 쓴 사실 하나", "evidence": "그 근거가 되는 기사 본문 내용 요약"}]}
checks에는 카드에 쓴 숫자·날짜·표결·인물 관련 사실을 빠짐없이 넣어. 사람이 원문과 대조할 목록이야.

기사:
"""


def parse(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("AI 응답에 JSON이 없어요")
    post = json.loads(m.group())
    cards = post.get("cards", [])
    # AI 출력은 믿지 않고 검사: 형식이 틀리면 게시물을 만들지 않음
    if post.get("category") not in CATEGORIES:
        raise ValueError(f"카테고리 오류: {post.get('category')}")
    if not 3 <= len(cards) <= 10:  # 인스타 캐러셀은 최대 10장
        raise ValueError(f"카드 수 오류: {len(cards)}")
    if any(c.get("type") not in TYPES for c in cards):
        raise ValueError("알 수 없는 카드 종류")
    if not post.get("sources"):
        raise ValueError("출처 없음")
    for c in cards:
        # AI가 본문을 문장 목록으로 주는 경우가 있어 글자로 맞춤 (12/24·25 실패 원인)
        for k in ("heading", "body", "number"):
            if isinstance(c.get(k), list):
                c[k] = "\n".join(map(str, c[k]))
        if "items" in c and not isinstance(c["items"], list):
            c["items"] = [str(c["items"])]
        # 단위 없는 한 자리 숫자("1")나 숫자 없는 값은 숫자 카드로 쓸 가치가 없어 본문 카드로 바꿈
        num = str(c.get("number", ""))
        if c["type"] == "number" and (not re.search(r"\d", num) or re.fullmatch(r"\d", num.strip())):
            c["type"] = "text"
            c.pop("number", None)
    post.setdefault("caption", "")
    # 인스타는 게시물당 해시태그 5개까지 (2025-12부터): 채널 고유 태그 + AI 태그 4개
    tags = ["3분테크"] + [str(t).lstrip("#").replace(" ", "") for t in post.get("hashtags", [])]
    post["hashtags"] = list(dict.fromkeys(t for t in tags if t))[:5]
    post["checks"] = [x for x in post.get("checks", []) if isinstance(x, dict) and x.get("claim")]
    post["warnings"] = lint(post)
    return post


def lint(post):
    """사람이 Issue에서 볼 자동 점검 결과. 막지는 않고 알려만 줌."""
    warns = []
    for i, c in enumerate(post["cards"], 1):
        text = " ".join([c.get("heading", ""), c.get("body", "")] + c.get("items", []))
        if len(c.get("body", "")) > BODY_LIMIT:
            warns.append(f"{i}번 카드 본문이 {len(c['body'])}자예요 ({BODY_LIMIT}자 이하 권장)")
        if re.search(r"니다[.!?]?(\s|$)", text):
            warns.append(f"{i}번 카드에 '~니다' 말투가 섞였어요")
        for w in HYPE_WORDS:
            if w in text:
                warns.append(f"{i}번 카드에 '{w}' 표현이 있어요. 원문에 있는 말인지 확인하세요")
    if not post["checks"]:
        warns.append("AI가 근거 목록(checks)을 주지 않았어요. 사실 확인을 꼼꼼히 하세요")
    return warns


def article_text(url, limit=4000):
    """기사 페이지에서 본문 글자만 대충 뽑음. 실패하면 빈 문자열."""
    try:
        r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0 (cardnews bot)"})
        r.raise_for_status()
    except requests.RequestException as e:
        print(f"본문 가져오기 실패: {url} ({e})")
        return ""
    r.encoding = r.apparent_encoding or r.encoding
    page = re.sub(r"(?is)<(script|style|nav|header|footer|aside)\b.*?</\1>", " ", r.text)
    # shortcut: 사이트별 본문 영역을 고르지 않고 문단(<p>)만 모음, 메뉴 글자가 섞이면 사이트별 선택자 추가
    paras = [html.unescape(re.sub(r"<[^>]+>", "", p)).strip() for p in re.findall(r"(?is)<p\b[^>]*>(.*?)</p>", page)]
    return "\n".join(p for p in paras if len(p) > 30)[:limit]


def pick(articles):
    listing = "\n".join(f"{i}. ({a.get('published', '')}) [{a['source']}] {a['title']}\n   {a['summary'][:200]}"
                        for i, a in enumerate(articles))
    try:
        idx = [int(i) for i in json.loads(re.search(r"\{.*\}", ask(PICK_PROMPT.replace("{category_rule}", CATEGORY_GUIDE) + listing), re.S).group())["pick"]]
        chosen = [articles[i] for i in idx if 0 <= i < len(articles)][:3]
    except (AttributeError, ValueError, KeyError, TypeError):
        chosen = []
    return chosen or articles[:1]  # 고르기에 실패하면 가장 앞 기사로


def write(articles):
    if not articles:
        raise ValueError("새 기사가 없어요")
    # 최신 기사부터 최대 40개만 후보로 (무료 한도 아끼기)
    articles = sorted(articles, key=lambda a: a.get("published", ""), reverse=True)[:40]
    chosen = pick(articles)
    print("고른 기사:", [a["title"] for a in chosen])
    material = "\n\n".join(
        f"[{a['source']}] {a['title']} ({a['url']})\n게시: {a.get('published', '')}\n"
        f"{article_text(a['url']) or '(본문을 못 가져와 요약만 있음) ' + a['summary']}"
        for a in chosen)
    rule = f"\n[분야] category는 아래 기준으로 정해. 보안·통신·플랫폼처럼 AI나 반도체가 중심이 아닌 이슈는 IT야.\n{CATEGORY_GUIDE}\n"
    return parse(ask(WRITE_PROMPT.replace("기사:\n", rule + "기사:\n") + material))


def ask(prompt):
    """혼잡·시간 초과면 기다렸다 재시도하고, 그래도 안 되면 가벼운 모델로 한 번 더."""
    last = None
    for model in (MODEL, FALLBACK_MODEL):
        for wait in [0] + RETRY_WAITS:
            time.sleep(wait)
            try:
                r = requests.post(API_URL, timeout=300,
                                  headers={"Authorization": f"Bearer {os.environ['GEMINI_API_KEY']}"},
                                  json={"model": model, "max_tokens": 8000,
                                        "messages": [{"role": "user", "content": prompt}]})
            except requests.Timeout:
                last = f"{model}: 시간 초과"
                print(f"{last}, 다시 시도")
                continue
            if r.status_code == 429 or r.status_code >= 500:
                last = f"{model}: 상태 {r.status_code} {r.text[:200]!r}"
                print(f"{last}, 다시 시도")
                continue
            try:
                return r.json()["choices"][0]["message"]["content"]
            except (ValueError, KeyError, IndexError, TypeError):
                # 키·모델 이름 오류 등은 다시 해도 똑같으니 바로 멈추고 응답을 보여 줌
                raise RuntimeError(f"AI 응답 이상 (상태 {r.status_code}): {r.text[:500]!r}")
    raise RuntimeError(f"AI 서버가 계속 혼잡해요. 나중에 다시 실행하세요. 마지막 오류: {last}")
