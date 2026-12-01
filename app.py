"""Markdown Studio: giao diện Streamlit."""
from pathlib import Path

import streamlit as st

import core

st.set_page_config(page_title="Markdown Studio", page_icon="📄", layout="centered")
st.markdown(
    f"<style>{(Path(__file__).parent / 'style.css').read_text(encoding='utf-8')}</style>",
    unsafe_allow_html=True,
)

OCR_MODES = {"Tự động, chỉ khi cần": "auto", "Luôn dùng OCR": "force", "Tắt OCR": "off"}
PREVIEW_LIMIT = 15_000


@st.cache_resource
def installed_langs() -> list[str]:
    return core.ocr_languages()


def section(num: str, title: str) -> None:
    st.markdown(
        f'<div class="sec"><span class="sec-num">{num}</span>'
        f'<span class="sec-title">{title}</span></div>',
        unsafe_allow_html=True,
    )


def run(files, mode: str, lang: str) -> None:
    bar, status = st.progress(0.0), st.empty()
    results = []
    for i, f in enumerate(files):
        def tick(msg: str, i=i, name=f.name) -> None:
            status.caption(f"Tệp {i + 1}/{len(files)}, {name}: {msg}")

        tick("bắt đầu")
        results.append(core.convert(f.name, f.getvalue(), mode, lang, tick))
        bar.progress((i + 1) / len(files))
    bar.empty()
    status.empty()
    st.session_state.results = results
    st.session_state.zip = core.build_zip(results)


def show_results(results: list[core.Result]) -> None:
    ok = [r for r in results if r.ok]
    chars = sum(len(r.markdown) for r in ok)
    cells = [(len(results), "Tệp"), (len(ok), "Thành công"), (len(results) - len(ok), "Lỗi"), (f"{chars:,}", "Ký tự")]
    st.markdown(
        '<div class="stats">' + "".join(f'<div class="stat"><b>{v}</b><span>{k}</span></div>' for v, k in cells) + "</div>",
        unsafe_allow_html=True,
    )
    if ok:
        st.download_button(
            "Tải tất cả (.zip)", st.session_state.zip, "markdown-output.zip",
            mime="application/zip", type="primary", on_click="ignore",
        )
    st.write("")
    for i, r in enumerate(results):
        with st.expander(f"{'✓' if r.ok else '✕'}  {r.name}"):
            if not r.ok:
                st.error(r.error)
                continue
            st.caption(f"Phương pháp: {r.method}. {len(r.markdown):,} ký tự.")
            if r.note:
                st.warning(r.note)
            shown = r.markdown[:PREVIEW_LIMIT]
            if len(r.markdown) > PREVIEW_LIMIT:
                st.caption(f"Chỉ hiển thị {PREVIEW_LIMIT:,} ký tự đầu. Tệp tải về có đầy đủ.")
            preview, raw = st.tabs(["Xem trước", "Markdown"])
            preview.markdown(shown)
            raw.code(shown, language="markdown")
            st.download_button(
                f"Tải {r.out_name}", r.markdown, r.out_name,
                mime="text/markdown", key=f"dl_{i}", on_click="ignore",
            )


# ---------- Giao diện ----------
st.markdown(
    '<div class="brand">Markdown Studio</div>'
    '<h1 class="display">Biến tài liệu thành Markdown sạch.</h1>'
    '<p class="lede">PDF, Word, PowerPoint, Excel, ảnh và PDF scan. '
    "Tải nhiều tệp cùng lúc, nhận kết quả từng tệp hoặc một gói ZIP.</p>",
    unsafe_allow_html=True,
)

section("1", "Chọn tệp")
files = st.file_uploader(
    "Tệp", type=[e.lstrip(".") for e in core.SUPPORTED],
    accept_multiple_files=True, label_visibility="collapsed",
)

section("2", "Tùy chọn OCR")
langs = installed_langs()
c1, c2 = st.columns(2)
if langs:
    mode_label = c1.selectbox("Chế độ", list(OCR_MODES), help="Tự động: chỉ OCR khi PDF không có lớp chữ.")
    default = [l for l in ("vie", "eng") if l in langs] or langs[:1]
    picked = c2.multiselect("Ngôn ngữ trong tài liệu", langs, default=default)
    mode, lang = OCR_MODES[mode_label], "+".join(picked) or "eng"
else:
    mode, lang = "off", ""
    st.info("Chưa tìm thấy Tesseract. Thêm tesseract-ocr và tesseract-ocr-vie vào packages.txt để dùng OCR.")

section("3", "Chuyển đổi")
if st.button("Chuyển sang Markdown", type="primary", disabled=not files):
    run(files, mode, lang)
if not files:
    st.caption("Chọn ít nhất một tệp ở bước 1 để bắt đầu.")

if st.session_state.get("results"):
    section("4", "Kết quả")
    show_results(st.session_state.results)
