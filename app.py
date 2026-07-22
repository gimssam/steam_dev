"""
생성형 AI 튜터형 파이썬 알고리즘 트레이닝 캠프 — Streamlit 시연용 데모

실행: streamlit run app.py

- OPENAI_API_KEY 환경변수가 설정되어 있으면 실제 AI로 문제 생성 · 피드백 생성
- 설정되어 있지 않으면 샘플 문제은행 + 템플릿 피드백으로 자동 대체(오프라인 시연 가능)

깃허브 레포지토리 : https://github.com/gimssam/steam_dev

참고: Streamlit Cloud 배포 시에는 Secrets에 OPENAI_API_KEY를 등록해야 함
업로드 URL : https://steamdev-kmqwds4teskszsezcfu6yv.streamlit.app/
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from typing import Dict, List, Optional

import streamlit as st
from dotenv import load_dotenv

# ---------------------------------------------------------
# .env 파일에서 환경변수 로드 (로컬 개발용)
# ---------------------------------------------------------
load_dotenv()  # 프로젝트 루트의 .env 파일을 읽어 os.environ에 반영


def _get_openai_key() -> str:
    """로컬(.env)과 Streamlit Cloud(Secrets) 양쪽에서 키를 찾는다."""
    key = os.environ.get("OPENAI_API_KEY")
    if key:
        return key
    try:
        # Streamlit Cloud에 등록한 Secrets에서 시도
        return st.secrets.get("OPENAI_API_KEY", "")
    except Exception:
        return ""


# ---------------------------------------------------------
# AI 클라이언트 (선택적)
# ---------------------------------------------------------
OPENAI_API_KEY = _get_openai_key()
API_AVAILABLE = bool(OPENAI_API_KEY)
if API_AVAILABLE:
    import openai
    client = openai.OpenAI(api_key=OPENAI_API_KEY)
MODEL = "gpt-4o-mini"

DIAGNOSTIC_SET = [
    {"id": "d1", "type": "반복문", "difficulty": 1, "label": "for/while 반복문으로 1~10 합을 구할 수 있다"},
    {"id": "d2", "type": "조건문", "difficulty": 1, "label": "if/elif/else로 조건 분기를 작성할 수 있다"},
    {"id": "d3", "type": "자료구조", "difficulty": 2, "label": "리스트·딕셔너리를 활용해 데이터를 다룰 수 있다"},
    {"id": "d4", "type": "재귀", "difficulty": 3, "label": "재귀 함수로 팩토리얼을 구현할 수 있다"},
    {"id": "d5", "type": "정렬", "difficulty": 3, "label": "정렬 알고리즘의 시간복잡도를 설명할 수 있다"},
]

# 오프라인(모의) 문제은행 — API 키가 없을 때 사용
MOCK_PROBLEM_BANK: Dict[int, List[Dict]] = {
    1: [{
        "title": "두 수의 합", "type": "조건문",
        "description": "정수 두 개를 입력받아 합을 반환하는 solve(a, b) 함수를 작성하라.",
        "difficulty": 1,
        "test_cases": [{"input": "2, 3", "output": "5"}, {"input": "-1, 1", "output": "0"}],
        "hint": "a + b를 그대로 반환하면 된다.",
        "solution": "def solve(a, b):\n    return a + b",
    }],
    2: [{
        "title": "짝수 합 구하기", "type": "반복문",
        "description": "1부터 n까지의 짝수 합을 반환하는 solve(n) 함수를 작성하라.",
        "difficulty": 2,
        "test_cases": [{"input": "10", "output": "30"}, {"input": "1", "output": "0"}],
        "hint": "range(2, n+1, 2)를 활용해보자.",
        "solution": "def solve(n):\n    return sum(range(2, n + 1, 2))",
    }],
    3: [{
        "title": "리스트 최댓값 인덱스", "type": "자료구조",
        "description": "정수 리스트를 입력받아 최댓값의 인덱스를 반환하는 solve(nums) 함수를 작성하라.",
        "difficulty": 3,
        "test_cases": [{"input": "[3, 1, 4, 1, 5]", "output": "4"}, {"input": "[7]", "output": "0"}],
        "hint": "리스트.index(max(리스트))를 활용해보자.",
        "solution": "def solve(nums):\n    return nums.index(max(nums))",
    }],
    4: [{
        "title": "팩토리얼", "type": "재귀",
        "description": "n의 팩토리얼을 재귀로 계산하는 solve(n) 함수를 작성하라.",
        "difficulty": 4,
        "test_cases": [{"input": "5", "output": "120"}, {"input": "0", "output": "1"}],
        "hint": "n == 0 또는 1일 때 종료 조건을 잡아보자.",
        "solution": "def solve(n):\n    if n <= 1:\n        return 1\n    return n * solve(n - 1)",
    }],
    5: [{
        "title": "버블 정렬", "type": "정렬",
        "description": "정수 리스트를 오름차순으로 정렬해 반환하는 solve(nums) 함수를 작성하라 (내장 sort 금지).",
        "difficulty": 5,
        "test_cases": [{"input": "[5, 2, 4, 1]", "output": "[1, 2, 4, 5]"}, {"input": "[1]", "output": "[1]"}],
        "hint": "인접한 두 원소를 비교하며 자리를 바꿔보자.",
        "solution": "def solve(nums):\n    nums = list(nums)\n    n = len(nums)\n    for i in range(n):\n        for j in range(n - i - 1):\n            if nums[j] > nums[j + 1]:\n                nums[j], nums[j + 1] = nums[j + 1], nums[j]\n    return nums",
    }],
}


# ---------------------------------------------------------
# 파이프라인 함수
# ---------------------------------------------------------
def run_diagnostic(answers: Dict[str, bool]) -> int:
    score = sum(q["difficulty"] for q in DIAGNOSTIC_SET if answers.get(q["id"]))
    return min(5, max(1, round(score / 2)))


def generate_problem(level: int, weak_type: Optional[str]) -> Dict:
    if API_AVAILABLE:
        prompt = f"""다음 조건에 맞는 파이썬 알고리즘 문제를 JSON으로 생성하라.
- 난이도: {level} (1~5)
- 취약 유형 우선 출제: {weak_type or "없음"}
- 형식: {{"title": str, "description": str, "type": str,
          "difficulty": int, "test_cases": [{{"input": str, "output": str}}],
          "hint": str, "solution": str}}
- title, description, type, hint는 반드시 한국어로 작성하라. 영어 단어나 문장을 절대 사용하지 말 것.
- solution은 실제로 동작하는 완전한 "def solve(...):" 함수 코드 전체를 문자열로 작성하라 (주석/설명 없이 코드만).
- test_cases의 input은 반드시 solve() 함수를 호출할 때 그대로 괄호 안에 넣을 수 있는 파이썬 리터럴 형태로만 작성하라.
  예: 인자가 하나인 리스트면 "[3, 1, 4]", 인자가 두 개면 "2, 3" 처럼 작성한다. "nums=[1,2]"처럼 변수명이나 등호를 절대 포함하지 말 것.
- test_cases의 input/output 값만 예외적으로 코드 형식(숫자, 리스트 등)을 그대로 사용해도 된다.
설명 없이 JSON만 출력하라."""
        try:
            resp = client.chat.completions.create(
                model=MODEL,
                max_tokens=800,
                messages=[
                    {"role": "system", "content": "너는 한국어로만 응답하는 파이썬 알고리즘 문제 출제자다. 모든 자연어 텍스트(제목, 설명, 힌트, 유형)는 예외 없이 한국어로 작성한다."},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
            )
            return json.loads(resp.choices[0].message.content)
        except Exception as e:
            st.error(
                f"⚠️ OpenAI API 호출에 실패해 오프라인 문제은행으로 대체합니다.\n\n"
                f"에러 내용: {type(e).__name__}: {e}\n\n"
                f"→ OpenAI 대시보드에서 결제 수단 등록 여부와 API 키의 모델 접근 권한을 확인해보세요.",
                icon="🚨",
            )

    # 오프라인 모의 문제 (API 미사용 또는 API 호출 실패 시)
    return MOCK_PROBLEM_BANK.get(level, MOCK_PROBLEM_BANK[1])[0]


def _values_match(actual_raw: str, expected_raw: str) -> bool:
    """문자열을 최대한 파이썬 값으로 변환해 비교한다.
    (공백·소수점 표기 등 형식 차이로 인한 오탐을 줄이기 위함)"""
    actual_raw = actual_raw.strip()
    expected_raw = expected_raw.strip()
    if actual_raw == expected_raw:
        return True
    try:
        import ast
        actual_val = ast.literal_eval(actual_raw)
        expected_val = ast.literal_eval(expected_raw)
        return actual_val == expected_val
    except Exception:
        return False


def grade_submission(code: str, test_cases: List[Dict]) -> Dict:
    passed = 0
    details = []  # 케이스별 상세 결과 (디버그용)
    start = time.time()
    for case in test_cases:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write(code + f"\nprint(solve({case['input']}))")
            path = f.name

        detail = {
            "input": case["input"],
            "expected": str(case["output"]),
            "actual": "",
            "error": "",
            "ok": False,
        }
        try:
            result = subprocess.run(
                [sys.executable, path], capture_output=True, text=True, timeout=3
            )
            detail["actual"] = result.stdout.strip()
            if result.returncode != 0:
                detail["error"] = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "실행 오류"
            elif _values_match(result.stdout, str(case["output"])):
                detail["ok"] = True
                passed += 1
        except subprocess.TimeoutExpired:
            detail["error"] = "실행 시간 초과 (3초)"
        except Exception as e:
            detail["error"] = str(e)

        details.append(detail)

    elapsed = time.time() - start
    accuracy = passed / len(test_cases) if test_cases else 0.0
    return {
        "accuracy": accuracy,
        "elapsed_sec": round(elapsed, 3),
        "passed": passed,
        "total": len(test_cases),
        "details": details,
    }


def generate_feedback(problem: Dict, grade: Dict, code: str) -> str:
    if API_AVAILABLE:
        prompt = f"""학습자 코드와 채점 결과를 보고, 격려와 개선점을 포함한
2~3문장의 한국어 피드백을 작성하라. 정답 코드를 직접 알려주지 말 것.

문제: {problem['title']} ({problem['type']}, 난이도 {problem['difficulty']})
정답률: {grade['accuracy'] * 100:.0f}%
제출 코드:
{code}"""
        try:
            resp = client.chat.completions.create(
                model=MODEL,
                max_tokens=300,
                messages=[{"role": "user", "content": prompt}],
            )
            return resp.choices[0].message.content
        except Exception as e:
            st.warning(f"⚠️ AI 피드백 생성에 실패해 기본 피드백으로 대체합니다. ({type(e).__name__})", icon="🚨")

    # 오프라인 템플릿 피드백 (API 미사용 또는 API 호출 실패 시)
    if grade["accuracy"] == 1.0:
        return f"모든 테스트케이스를 통과했습니다. '{problem['type']}' 유형에 대한 이해가 탄탄해 보여요. 다음 단계로 넘어가볼까요?"
    if grade["accuracy"] >= 0.5:
        return f"절반 이상 통과했지만 일부 케이스에서 막혔어요. 힌트: {problem['hint']}"
    return f"이번 문제는 다소 어려웠던 것 같아요. '{problem['type']}' 개념을 다시 살펴본 뒤, 힌트('{problem['hint']}')를 참고해 재도전해보세요."


# ---------------------------------------------------------
# Streamlit 세션 상태 초기화
# ---------------------------------------------------------
if "level" not in st.session_state:
    st.session_state.level = 1
    st.session_state.history = []          # [{type, accuracy, elapsed_sec}]
    st.session_state.weak_types = {}       # {type: count}
    st.session_state.diagnosed = False
    st.session_state.current_problem = None


# ---------------------------------------------------------
# UI
# ---------------------------------------------------------
st.set_page_config(page_title="AI 튜터형 파이썬 알고리즘 트레이닝 캠프", page_icon="🐍", layout="centered")

st.title("🐍 생성형 AI 튜터형 파이썬 알고리즘 트레이닝 캠프")
st.caption("AI가 학습자 수준별로 문제를 생성 · 채점 · 피드백하는 적응형 코딩 교육 모델 — 시연용 데모")

if not API_AVAILABLE:
    st.info("OPENAI_API_KEY가 설정되지 않아 오프라인 모의 문제은행 · 템플릿 피드백으로 동작합니다. (로컬: .env 파일 / 배포: Streamlit Cloud의 Secrets 설정을 확인하세요)", icon="ℹ️")

learner_name = st.sidebar.text_input("학습자 이름", value="홍길동")
step = st.sidebar.radio("단계 선택", ["1. 진단 테스트", "2. AI 트레이닝", "3. 성장 리포트"])

# ---------------- 1. 진단 테스트 ----------------
if step == "1. 진단 테스트":
    st.header("1단계 · 진단 테스트")
    st.write("아래 항목 중 스스로 할 수 있다고 생각하는 것에 체크하세요.")

    answers = {}
    for q in DIAGNOSTIC_SET:
        answers[q["id"]] = st.checkbox(q["label"], key=q["id"])

    if st.button("진단 완료 → 레벨 산정"):
        level = run_diagnostic(answers)
        st.session_state.level = level
        st.session_state.diagnosed = True
        st.success(f"{learner_name}님의 초기 레벨은 **{level} / 5** 입니다. 왼쪽에서 '2. AI 트레이닝'으로 이동하세요.")

# ---------------- 2. AI 트레이닝 ----------------
elif step == "2. AI 트레이닝":
    st.header("2단계 · AI 튜터 실전 트레이닝")
    st.write(f"현재 레벨: **{st.session_state.level} / 5**")

    if st.button("새 문제 받기"):
        weak_type = max(st.session_state.weak_types, key=st.session_state.weak_types.get, default=None)
        with st.spinner("AI가 문제를 생성하는 중..."):
            st.session_state.current_problem = generate_problem(st.session_state.level, weak_type)

    problem = st.session_state.current_problem
    if problem:
        st.subheader(f"📌 {problem['title']}  ({problem['type']} · 난이도 {problem['difficulty']})")
        st.write(problem["description"])
        with st.expander("힌트 보기"):
            st.write(problem["hint"])

        code = st.text_area(
            "코드를 작성하세요 (solve 함수 형태)",
            value="def solve(*args):\n    # 여기에 코드를 작성하세요\n    pass",
            height=180,
        )

        if st.button("제출 및 채점"):
            with st.spinner("채점 중..."):
                grade = grade_submission(code, problem["test_cases"])
                feedback = generate_feedback(problem, grade, code)

            col1, col2, col3 = st.columns(3)
            col1.metric(
                "정답률", f"{grade['accuracy'] * 100:.0f}%",
                help="전체 테스트 케이스 중 몇 %를 통과했는지를 나타냅니다.",
            )
            col2.metric(
                "통과 케이스", f"{grade['passed']} / {grade['total']}",
                help="전체 테스트 케이스 개수 중 실제로 통과한 개수입니다. 예: 4/5면 5개 중 4개는 정답, 1개는 오답이라는 뜻입니다.",
            )
            col3.metric(
                "실행시간", f"{grade['elapsed_sec']}초",
                help="제출한 코드가 모든 테스트 케이스를 실행하는 데 걸린 총 시간입니다. 코드의 효율성(시간복잡도)을 가늠하는 참고 지표이며, 3초를 넘긴 케이스는 시간 초과로 처리됩니다.",
            )

            st.info(feedback, icon="🤖")

            with st.expander("🔍 채점 상세 보기 (입력 / 기대값 / 실제 출력)"):
                st.caption(
                    "각 테스트 케이스마다 '어떤 입력을 넣었을 때 / 원래 나와야 할 정답이 뭐였고 / "
                    "실제로 내 코드가 뭘 출력했는지'를 그대로 보여줍니다. "
                    "코드가 에러 없이 실행됐지만 값이 다르면 로직 오류, 에러 메시지가 있으면 실행 자체가 실패한 것입니다."
                )
                for i, d in enumerate(grade["details"], 1):
                    status = "✅ 통과" if d["ok"] else "❌ 실패"
                    st.write(f"**케이스 {i}** — {status}")
                    st.code(
                        f"입력: {d['input']}\n기대값: {d['expected']}\n실제 출력: {d['actual']}"
                        + (f"\n에러: {d['error']}" if d["error"] else ""),
                        language="text",
                    )

            solution = problem.get("solution")
            if solution:
                with st.expander("✅ 모범 답안 보기"):
                    st.code(solution, language="python")
            else:
                st.caption("이 문제에는 등록된 모범 답안이 없습니다.")

            # 오답 패턴 및 이력 갱신
            if grade["accuracy"] < 1.0:
                st.session_state.weak_types[problem["type"]] = (
                    st.session_state.weak_types.get(problem["type"], 0) + 1
                )
            st.session_state.history.append({
                "title": problem["title"], "type": problem["type"],
                "accuracy": grade["accuracy"], "elapsed_sec": grade["elapsed_sec"],
            })

            # 레벨 조정
            if grade["accuracy"] == 1.0 and st.session_state.level < 5:
                st.session_state.level += 1
                st.toast(f"레벨 업! 현재 레벨 {st.session_state.level}", icon="⬆️")
            elif grade["accuracy"] < 0.5 and st.session_state.level > 1:
                st.session_state.level -= 1
                st.toast(f"레벨 다운. 현재 레벨 {st.session_state.level}", icon="⬇️")
    else:
        st.write("‘새 문제 받기’ 버튼을 눌러 트레이닝을 시작하세요.")

# ---------------- 3. 성장 리포트 ----------------
else:
    st.header("3단계 · 성장 리포트")
    history = st.session_state.history

    if not history:
        st.write("아직 풀이 이력이 없습니다. '2. AI 트레이닝'에서 문제를 먼저 풀어보세요.")
    else:
        total = len(history)
        avg_acc = sum(h["accuracy"] for h in history) / total

        col1, col2, col3 = st.columns(3)
        col1.metric("현재 레벨", f"{st.session_state.level} / 5")
        col2.metric("누적 풀이 수", total)
        col3.metric("평균 정답률", f"{avg_acc * 100:.1f}%")

        st.subheader("정답률 추이")
        st.line_chart({"정답률": [h["accuracy"] for h in history]})

        if st.session_state.weak_types:
            st.subheader("취약 유형")
            st.bar_chart(st.session_state.weak_types)

        st.subheader("풀이 이력")
        st.table(history)