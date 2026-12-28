"""승인된 Issue 본문 → 인스타그램 캐러셀 게시.

환경변수: ISSUE_BODY, GITHUB_REPOSITORY, IG_USER_ID, IG_ACCESS_TOKEN
"""
import json
import os
import re
import time
from pathlib import Path

import requests

ROOT = Path(__file__).parent
API = "https://graph.facebook.com/" + os.environ.get("IG_API_VERSION", "v26.0")


def parse_issue(body):
    post_dir = re.search(r"<!-- post: (\S+) -->", body)
    caption = re.search(r"<!-- caption -->\s*(.*?)\s*<!-- /caption -->", body, re.S)
    if not post_dir or not caption:
        raise ValueError("Issue 본문에서 post 경로나 caption 표시를 찾지 못했어요 (주석 줄을 지우지 마세요)")
    if not re.fullmatch(r"posts/[\w-]+", post_dir.group(1)):  # Issue 본문은 수정 가능하니 경로 검사
        raise ValueError("잘못된 post 경로")
    caption = caption.group(1).replace("\r\n", "\n")
    # 인스타는 해시태그 5개까지: 예전 초안처럼 더 많으면 6번째부터 뺌
    tags = re.findall(r"#\S+", caption)
    for t in tags[5:]:
        caption = caption.replace(t, "", 1)
    caption = re.sub(r"[ \t]+\n", "\n", re.sub(r"[ \t]{2,}", " ", caption)).strip()
    if len(caption) > 2200:  # 인스타 캡션 한도
        raise ValueError("캡션이 2200자를 넘어요")
    return post_dir.group(1), caption


def call(method, path, **params):
    params["access_token"] = os.environ["IG_ACCESS_TOKEN"]
    r = requests.request(method, f"{API}/{path}", params=params, timeout=60)
    if not r.ok:
        raise RuntimeError(f"인스타 API 오류 {r.status_code}: {r.text}")
    return r.json()


def wait_ready(container_id):
    for _ in range(30):
        status = call("GET", container_id, fields="status_code")["status_code"]
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"컨테이너 상태 {status}")
        time.sleep(5)
    raise RuntimeError("컨테이너 준비 시간 초과")


def publish(body):
    post_dir, caption = parse_issue(body)
    n = len(json.loads((ROOT / post_dir / "post.json").read_text(encoding="utf-8"))["cards"])
    repo, ig = os.environ["GITHUB_REPOSITORY"], os.environ["IG_USER_ID"]
    # shortcut: 공개 저장소의 raw 주소로 이미지를 넘김. 저장소를 비공개로 바꾸면 GitHub Pages나 R2로 옮겨야 함
    urls = [f"https://raw.githubusercontent.com/{repo}/main/{post_dir}/{i}.jpg" for i in range(1, n + 1)]
    children = []
    for url in urls:
        cid = call("POST", f"{ig}/media", image_url=url, is_carousel_item="true")["id"]
        wait_ready(cid)
        children.append(cid)
    carousel = call("POST", f"{ig}/media", media_type="CAROUSEL", children=",".join(children), caption=caption)["id"]
    wait_ready(carousel)
    media_id = call("POST", f"{ig}/media_publish", creation_id=carousel)["id"]
    print(f"게시 완료: {media_id}")
    return media_id


if __name__ == "__main__":
    publish(os.environ["ISSUE_BODY"])
