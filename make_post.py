"""매일 실행: 수집 → AI 작성 → 이미지 → posts/날짜/ 에 저장 + GitHub Issue 본문(issue.md) 생성.

사용: python make_post.py            (실제 수집 + AI)
      python make_post.py --sample   (키 없이 sample_post.json으로 테스트)
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from render import render

ROOT = Path(__file__).parent
KST = timezone(timedelta(hours=9))


def issue_body(post, post_dir, repo, branch="main"):
    imgs = "\n".join(f"![{i}](https://raw.githubusercontent.com/{repo}/{branch}/{post_dir}/{i}.jpg)"
                     for i in range(1, len(post["cards"]) + 1))
    tags = " ".join("#" + t for t in post["hashtags"])
    src = "\n".join(f"- {s['name']} {s.get('url', '')}" for s in post["sources"])
    checks = "\n".join(f"- [ ] {c['claim']}  \n  ↳ 근거: {c.get('evidence', '')}" for c in post.get("checks", [])) or "- (없음)"
    warns = "\n".join(f"- ⚠️ {w}" for w in post.get("warnings", [])) or "- 문제 없음"
    return f"""<!-- post: {post_dir} -->
## 미리보기
{imgs}

## 캡션 (이 칸을 고치면 고친 내용으로 올라가요)
<!-- caption -->
{post['caption']}

{tags}
<!-- /caption -->

## 사실 확인 목록 (출처 기사와 대조하고 체크하세요)
{checks}

## 자동 점검
{warns}

## 출처
{src}

---
확인 후 **approved** 라벨을 붙이면 인스타그램에 올라가요. 올리지 않으려면 그냥 닫으세요.
"""


def main(sample=False):
    today = datetime.now(KST).strftime("%Y-%m-%d")
    if sample:
        post = json.loads((ROOT / "sample_post.json").read_text(encoding="utf-8"))
    else:
        from collect import collect
        from write import write
        post = write(collect())
    post["date"] = today
    post_dir = Path("posts") / today
    (ROOT / post_dir).mkdir(parents=True, exist_ok=True)
    (ROOT / post_dir / "post.json").write_text(json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8")
    render(ROOT / post_dir)
    repo = os.environ.get("GITHUB_REPOSITORY", "OWNER/REPO")
    (ROOT / post_dir / "issue.md").write_text(issue_body(post, post_dir.as_posix(), repo), encoding="utf-8")
    print(post_dir.as_posix())


if __name__ == "__main__":
    main(sample="--sample" in sys.argv)
