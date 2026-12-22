# 카드뉴스 자동화 (IT·AI·반도체)

매일 아침 7시에 뉴스를 모아 AI가 카드뉴스 초안을 만들고, GitHub Issue로 승인을 받으면 인스타그램에 올립니다.

```
RSS 수집(collect.py) → AI 작성(write.py) → 카드 이미지(render.py + editor.html)
→ 승인용 Issue 생성 → 'approved' 라벨 → 인스타 업로드(publish.py)
```

## 파일
| 파일 | 역할 |
|---|---|
| `editor.html` | 카드 디자인 편집기. 렌더러도 이 파일의 디자인을 그대로 씀 |
| `theme.json` | 채널 아이디, 배경(dark/light), 카테고리별 색 |
| `feeds.txt` | 수집할 RSS 주소 |
| `make_post.py` | 하루치 게시물 만들기 (`--sample`이면 키 없이 테스트) |
| `publish.py` | 승인된 Issue → 인스타 캐러셀 게시 |
| `.github/workflows/` | `daily.yml` 매일 초안, `publish.yml` 승인 시 업로드 |

## 내 컴퓨터에서 해보기
```bash
pip install -r requirements.txt
playwright install chromium
python make_post.py --sample      # posts/오늘날짜/ 에 1.jpg~5.jpg 생성
pytest -q
```
디자인 수정: `editor.html`을 브라우저로 열고 고친 뒤, CSS를 바꿨다면 파일에 저장하고 "테마 JSON 복사"로 `theme.json`을 갱신하세요.

## 처음 설정 (순서대로)
1. **GitHub 저장소를 공개(public)로 만들고 올리기.** 인스타 API가 이미지를 공개 주소에서 가져가기 때문이에요.
2. **AI:** 키 등록 필요 없음. Actions 안에서 GitHub Models(무료)를 GITHUB_TOKEN으로 호출해요. 모델을 바꾸려면 Settings → Secrets and variables → Actions → Variables에 `MODEL` 추가 (예: `openai/gpt-4.1-mini`)
3. **샘플로 테스트:** Actions 탭 → "매일 카드뉴스 초안" → Run workflow → sample 체크 → Issue가 생기는지 확인
4. **인스타 준비**
   - 인스타 계정을 프로페셔널(크리에이터 또는 비즈니스)로 전환
   - developers.facebook.com에서 앱 생성 → Instagram 제품 추가(Instagram 로그인 방식) → 권한 `instagram_business_basic`, `instagram_business_content_publish`
   - 액세스 토큰과 인스타 사용자 ID를 받아 Secrets에 `IG_ACCESS_TOKEN`, `IG_USER_ID`로 등록
   - 장기 토큰은 60일마다 갱신해야 해요 (아직 자동 갱신 없음)
5. 샘플 Issue에 `approved` 라벨을 붙여 실제 게시 테스트

## 매일 할 일
GitHub 앱 알림 → Issue에서 카드·캡션·출처 확인 → 필요하면 캡션 수정 → `approved` 라벨. 올리지 않을 거면 Issue를 닫으면 끝.
카드 문구 자체를 고치려면: `posts/날짜/post.json`을 편집기에 붙여넣어 고치고 → JSON 복사해서 파일에 저장 → `python render.py posts/날짜` → 커밋.

## 주의
- AI가 쓴 숫자·사실은 반드시 출처 기사와 대조하세요.
- 기사 문장과 사진을 그대로 쓰지 않게 프롬프트에 넣어 뒀지만, 최종 확인은 사람이 합니다.
- 폰트: Pretendard (SIL Open Font License, `fonts/Pretendard-LICENSE.txt`)
