"""기사 목록 → AI가 가장 중요한 이슈 하나를 골라 카드뉴스 post.json 초안 작성."""
import json
import os
import re
import time

import requests

# Gemini API 무료 등급 (OpenAI 호환 주소). 하루 1회면 무료 한도 안
API_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
MODEL = os.environ.get("MODEL") or "gemini-flash-latest"
FALLBACK_MODEL = "gemini-flash-lite-latest"  # 기본 모델이 붐비면 가벼운 모델로
RETRY_WAITS = [30, 90]  # 서버 혼잡(429·5xx)·시간 초과 때 기다렸다 다시 시도 (초)
CATEGORIES = {"IT", "AI", "반도체"}
TYPES = {"cover", "text", "number", "list", "outro"}

PROMPT = """너는 IT·AI·반도체 뉴스를 대학생과 취준생이 알기 쉽게 정리하는 인스타그램 카드뉴스 에디터야.
아래 기사 목록에서 오늘 가장 중요하고 파급력 있는 이슈 하나를 골라 카드뉴스를 만들어.
같은 이슈를 다룬 기사가 여러 개면 함께 참고해.

규칙:
- 기사 문장을 그대로 옮기지 말고 반드시 네 말로 다시 써. 직접 인용 금지.
- 기사에 없는 숫자나 사실을 지어내지 마. 확실하지 않으면 빼.
- 말투는 친근한 해요체. 전문용어는 처음 나올 때 쉽게 풀어줘.
- 강조할 단어는 **이렇게** 감싸. 카드 하나에 강조는 1~2개만.
- 카드 5~7장. 첫 장은 cover, 마지막 장은 outro.
- 카드 종류: cover(heading=제목 2~3줄, body=부제), text(heading, body), number(heading=라벨, number=짧은 숫자, body), list(heading, items 3개), outro(heading, body=앞으로 볼 점)
- 한 카드 본문은 90자 이내. 제목은 줄당 10자 안팎으로 \\n으로 줄바꿈.
- 마지막 전 카드 하나는 "취준생이라면" 관점(관련 직무, 채용, 공부할 것)을 담아.

JSON만 출력해:
{"category": "IT"|"AI"|"반도체", "cards": [...], "caption": "2~3줄 캡션", "hashtags": ["5~10개, # 없이"], "sources": [{"name": "매체명", "url": "기사 주소"}]}

기사 목록:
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
    post.setdefault("caption", "")
    post.setdefault("hashtags", [])
    return post


def write(articles):
    if not articles:
        raise ValueError("새 기사가 없어요")
    # shortcut: 무료 한도를 아끼려고 기사 25개·요약 150자로 자름, 유료로 바꾸면 늘려도 됨
    listing = "\n".join(f"- [{a['source']}] {a['title']} ({a['url']})\n  {a['summary'][:150]}" for a in articles[:25])
    return parse(ask(PROMPT + listing))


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
