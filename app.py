import streamlit as st
import pandas as pd
import json
from PIL import Image
from io import BytesIO

st.set_page_config(page_title="📚 책 정보 인식기", page_icon="📚", layout="wide")

st.title("📚 책장 사진으로 도서 목록 만들기")
st.markdown("책장 사진을 업로드하면 AI가 책의 **제목 · 저자 · 출판사**를 인식하여 엑셀 파일로 정리해드립니다.")

# ────────────────────────────────────────────────────────────────────────────────
# Sidebar – 설정
# ────────────────────────────────────────────────────────────────────────────────
# Streamlit Cloud Secrets에 등록된 키 우선 사용, 없으면 사용자 입력
_secret_key = st.secrets.get("GEMINI_API_KEY", "")

with st.sidebar:
    st.header("⚙️ 설정")

    if _secret_key:
        api_key = _secret_key
        st.success("✅ API Key가 설정되어 있습니다.")
    else:
        api_key = st.text_input("Gemini API Key", type="password", placeholder="AIza...")
        st.markdown("---")
        st.markdown("**API Key 발급 방법**")
        st.markdown("🔗 [Google AI Studio](https://aistudio.google.com/app/apikey)")

    st.markdown("---")
    st.caption("이미지는 서버에 저장되지 않습니다.")


# ────────────────────────────────────────────────────────────────────────────────
# AI 분석 함수
# ────────────────────────────────────────────────────────────────────────────────
# ────────────────────────────────────────────────────────────────────────────────
# 분석 함수
# ────────────────────────────────────────────────────────────────────────────────
PROMPT = """이 사진에서 보이는 모든 책의 정보를 추출해주세요.
책 등(spine)이나 표지에서 읽을 수 있는 제목, 저자명, 출판사를 최대한 파악해주세요.
한국 책은 한국어로, 외국 책은 원어로 표기해주세요.

반드시 아래 JSON 형식으로만 응답하세요 (설명 없이 JSON만):
{
  "books": [
    {
      "제목": "책 제목",
      "저자": "저자명",
      "출판사": "출판사명"
    }
  ]
}

정보를 확실히 읽을 수 없는 필드는 "확인불가"로 표시하세요."""


def analyze_with_gemini(img_bytes: bytes, api_key: str) -> list[dict]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[
            PROMPT,
            types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
        ],
        config=types.GenerateContentConfig(
            temperature=0,
            max_output_tokens=4096,
        ),
    )

    raw = response.text.strip()
    if "```" in raw:
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    data = json.loads(raw)
    return data.get("books", [])


# ────────────────────────────────────────────────────────────────────────────────
# Excel 생성
# ────────────────────────────────────────────────────────────────────────────────
def create_excel(df: pd.DataFrame) -> bytes:
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="도서목록")

        ws = writer.sheets["도서목록"]
        # 열 너비 자동 조정
        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 60)

        # 헤더 스타일
        from openpyxl.styles import Font, PatternFill, Alignment
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")

    return output.getvalue()


# ────────────────────────────────────────────────────────────────────────────────
# 메인 UI
# ────────────────────────────────────────────────────────────────────────────────
uploaded_file = st.file_uploader(
    "책장 사진을 업로드하세요 (JPG / PNG / WEBP)",
    type=["jpg", "jpeg", "png", "webp"],
    help="여러 권의 책이 보이는 사진을 업로드해주세요.",
)

if uploaded_file:
    col_img, col_result = st.columns([1, 1], gap="large")

    with col_img:
        st.image(uploaded_file, caption="업로드된 사진", use_container_width=True)

    with col_result:
        if not api_key:
            st.warning("⬅️ 사이드바에서 API Key를 먼저 입력해주세요." if not _secret_key else "API Key 로드 중 오류가 발생했습니다.")
        else:
            if st.button("🔍 책 정보 인식 시작", type="primary", use_container_width=True):
                with st.spinner("AI가 책 정보를 분석 중입니다... (10~30초 소요)"):
                    try:
                        img_bytes = uploaded_file.getvalue()

                        books = analyze_with_gemini(img_bytes, api_key)

                        if not books:
                            st.warning("책 정보를 인식하지 못했습니다. 더 선명한 사진을 사용해보세요.")
                        else:
                            st.session_state["books"] = books

                    except json.JSONDecodeError:
                        st.error("AI 응답을 파싱하는 데 실패했습니다. 다시 시도해주세요.")
                    except Exception as e:
                        st.error(f"오류가 발생했습니다: {e}")

# 결과 표시 (session_state 유지)
if "books" in st.session_state and st.session_state["books"]:
    books = st.session_state["books"]
    st.markdown("---")
    st.subheader(f"📋 인식된 도서 목록 ({len(books)}권)")

    df = pd.DataFrame(books, columns=["제목", "저자", "출판사"])

    # 편집 가능한 테이블
    edited_df = st.data_editor(
        df,
        use_container_width=True,
        num_rows="dynamic",
        column_config={
            "제목":    st.column_config.TextColumn("제목", width="large"),
            "저자":    st.column_config.TextColumn("저자", width="medium"),
            "출판사":  st.column_config.TextColumn("출판사", width="medium"),
        },
    )

    col_dl, col_clear = st.columns([3, 1])
    with col_dl:
        excel_data = create_excel(edited_df)
        st.download_button(
            label="⬇️ 엑셀 파일 다운로드",
            data=excel_data,
            file_name="도서목록.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            use_container_width=True,
        )
    with col_clear:
        if st.button("🗑️ 초기화", use_container_width=True):
            del st.session_state["books"]
            st.rerun()
