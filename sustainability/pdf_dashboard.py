"""在本機呈現與下載報告共用的評分結果。"""
from math import cos, sin, tau

import streamlit as st


def radar(categories):
    # 僅繪製固定量表名稱與本機換算的百分比，缺值留空。
    def point(index, radius):
        angle = tau * index / len(categories)
        return 210 + radius * sin(angle), 150 - radius * cos(angle)

    def polygon(radius):
        return " ".join(f"{x},{y}" for x, y in
                        (point(i, radius) for i in range(len(categories))))

    grid = [f'<polygon points="{polygon(r)}" fill="none" stroke="#c9ddd4"/>'
            for r in (25, 50, 75, 100)]
    labels, dots, points = [], [], []
    for i, (name, percent, _, _) in enumerate(categories):
        x, y = point(i, 100)
        grid.append(f'<line x1="210" y1="150" x2="{x}" y2="{y}" stroke="#c9ddd4"/>')
        x, y = point(i, 130)
        labels.append(f'<text x="{x}" y="{y}" text-anchor="middle" fill="#174c39" font-size="14">{name}</text>')
        if percent is None:
            continue
        x, y = point(i, percent)
        points.append(f"{x},{y}")
        dots.append(f'<circle cx="{x}" cy="{y}" r="4" fill="#146148"/>')
    if len(points) == len(categories):
        grid.append(f'<polygon points="{" ".join(points)}" stroke="#17634d" stroke-width="2" fill="#26986c" fill-opacity=".18"/>')
    st.image('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 300" role="img" aria-label="各類暫評百分比雷達圖">'
             + "".join(grid + labels + dots) + "</svg>", width="stretch")


def show_dashboard(data):
    st.divider()
    profile = data["profile"]
    st.text(f'{data["kind"]}　／　報導年度 {profile["年度"]}')
    st.subheader(profile["公司"].replace("[", "［").replace("<", "＜"))
    score = data["score"]
    matched, cap = data["matched"], data["applicable"]
    left, right = st.columns(2)
    with left.container(border=True):
        st.metric("AI 暫評", "保留總分" if score is None else f"{score:.1f} / 100")
        if score is not None:
            st.progress(score / 100)
        st.caption(f'已評權重 {data["covered"]:g} / {cap:g}')
    with right.container(border=True):
        st.metric("原文核對相符權重", f"{matched:g} / {cap:g}" if cap else "不適用")
        if cap:
            st.progress(float(matched / cap))
        st.caption("僅核對引文與指定頁文字，數據與判讀仍需查證。")
    if matched < data["covered"]:
        st.warning(f'暫評含 {data["covered"]-matched:g} 權重的未核實佐證，請對照原始 PDF。')
    if data["conflicts"]:
        st.warning("發現數值矛盾，相關項目暫停計分。請查看「揭露缺失與待查事項」。")
    if data["kpis"]:
        with st.container(horizontal=True):
            for label, value, page in data["kpis"]:
                st.metric(label, value, border=True, help=f"PDF 第 {page} 頁")

    with st.expander("執行摘要", expanded=True):
        st.text(data["summary"])
        st.text("\n".join(data["basic"]))
    st.subheader("各類揭露品質")
    categories = data["categories"]
    with st.container(border=True):
        bars, chart = st.columns(2, vertical_alignment="center")
        for name, percent, detail, _ in categories:
            if percent is None:
                bars.caption(detail)
            else:
                bars.progress(percent / 100, text=f"{name}　{percent:g}%")
        with chart:
            radar(categories)
        st.caption("各類得分 ÷ 適用配分。雷達圖每圈 25%，未完成或不適用的類別留空，僅在各類皆有分數時連線。")
    for _, _, detail, lines in categories:
        with st.expander(detail):
            st.text("\n".join(lines))
    if data["extra"]:
        with st.expander("未納入計分的分析"):
            st.text("\n".join(data["extra"]))
    with st.expander("揭露缺失與待查事項"):
        st.text("\n\n".join(data["conflicts"] + data["gaps"]) or "未列出具體缺失，仍須確認證據是否充分。")
    with st.expander("改善建議"):
        st.text("\n\n".join(data["actions"]) or "本次未提供具體建議。")
    with st.expander("台灣與國際規範比較"):
        if not data["comparisons"]:
            st.text("缺乏可核對的比較資料。")
        for explanation, source in data["comparisons"]:
            st.text(explanation)
            if source:
                st.caption(f'{source["section"]} · {source["version"]} · {source["obligation"]}')
                st.link_button(source["title"], source["url"])
            else:
                st.caption("官方來源無法核對，法規解讀待確認。")
    with st.expander("評估限制"):
        st.text(data["limits"])
