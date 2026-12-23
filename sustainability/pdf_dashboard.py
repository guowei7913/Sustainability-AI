"""在本機呈現與下載報告共用的評分結果。"""
from math import cos, sin, tau

import streamlit as st


def radar_svg(categories):
    """以原始軸序繪圖，只有兩端皆有值的邊才能構成扇區。"""
    def point(index, radius):
        angle = tau * index / len(categories)
        return f"{230 + radius * sin(angle):.2f},{183 - radius * cos(angle):.2f}"

    grid, labels, dots, areas, edges = [], [], [], [], []
    points = []
    for radius in (28, 56, 84, 112):
        ring = " ".join(point(i, radius) for i in range(len(categories)))
        grid.append(f'<polygon points="{ring}" fill="none" stroke="#bed6cb"/>')
    for i, (name, percent, _, _) in enumerate(categories):
        x, y = point(i, 112).split(",")
        grid.append(f'<line x1="230" y1="183" x2="{x}" y2="{y}" stroke="#d2e2da"/>')
        x, y = point(i, 152).split(",")
        value = "—" if percent is None else f"{percent:g}%"
        labels.append(f'<text x="{x}" y="{y}" text-anchor="middle" fill="#123D32" font-size="16">'
                      f'{name}<tspan x="{x}" dy="21" font-weight="bold">{value}</tspan></text>')
        if percent is None:
            points.append(None)
            continue
        pos = point(i, percent * 1.12)
        points.append(pos)
        x, y = pos.split(",")
        dots.append(f'<circle cx="{x}" cy="{y}" r="5" fill="#19765B" stroke="white" stroke-width="2"/>')
    if all(points):
        areas.append(f'<polygon points="{" ".join(points)}" stroke="#19765B" stroke-width="3"/>')
    else:
        for i, end in enumerate(points):
            start = points[i-1]
            if start and end:
                areas.append(f'<polygon points="230,183 {start} {end}"/>')
                edges.append(f'<polyline points="{start} {end}" fill="none" stroke="#19765B" stroke-width="3"/>')
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 460 366" role="img" aria-label="各類暫評百分比雷達圖">'
            + "".join(grid) + '<g fill="#17976e" fill-opacity=".24">' + "".join(areas)
            + "</g>" + "".join(edges + dots + labels) + "</svg>")


def coverage_bar(matched, covered, cap):
    segments = [("相符", matched, "#19765B"), ("未核實", covered-matched, "#bf7823"),
                ("待評", cap-covered, "#bacbc4")]
    bars = "".join(f'<span style="width:{100*weight/cap}%;background:{color}"></span>'
                   for _, weight, color in segments if weight)
    legend = "".join(f'<span><span style="color:{color}">■</span> {name} {weight:g}</span>'
                     for name, weight, color in segments)
    st.html(f'<div style="display:flex;height:10px;border-radius:6px;overflow:hidden">{bars}</div>'
            f'<div style="display:flex;flex-wrap:wrap;gap:4px 16px;margin-top:8px;font-size:.92rem">{legend}</div>')


def show_dashboard(data):
    st.divider()
    profile = data["profile"]
    st.text(f'{data["kind"]}　／　報導年度 {profile["年度"]}')
    st.subheader(profile["公司"].replace("[", "［").replace("<", "＜"))
    score = data["score"]
    matched, cap = data["matched"], data["applicable"]
    covered = data["covered"]
    if data["coverage"]:
        st.caption(data["coverage"])
    left, right = st.columns(2)
    with left.container(border=True, height="stretch"):
        if score is None:
            subtotal = f'{data["earned"].normalize():f} / {covered.normalize():f}' if covered else "尚無可計分項目"
            st.metric("AI 暫評 · 已評小計", subtotal)
            if covered:
                st.progress(float(data["earned"] / covered))
            st.caption(f"總分待確認，尚有 {cap-covered:g} 權重未評。" if cap else "無適用項目。")
        else:
            st.metric("AI 暫評", f"{score:.1f} / 100")
            st.progress(score / 100)
            st.caption(f"已評權重 {covered:g} / {cap:g}")
    with right.container(border=True, height="stretch"):
        st.metric("已評項目中引文相符權重", f"{matched:g} / {cap:g}" if cap else "不適用")
        if cap:
            coverage_bar(matched, covered, cap)
        st.caption("文字相符僅代表引文出現在指定頁面。")
    if matched < data["covered"]:
        st.warning(f'暫評含 {data["covered"]-matched:g} 權重的未核實佐證，請對照原始 PDF。')
    if data["conflicts"]:
        st.warning("有數據或佐證待核對，保留 AI 暫評，未經認證。請查看「揭露缺失與待查事項」。")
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
            st.image(radar_svg(categories), width="stretch")
        st.caption("各類得分 ÷ 適用配分。雷達圖每圈 25%，未完成或不適用的類別留空，只連接相鄰且有分數的類別。")
    for _, _, detail, lines in categories:
        with st.expander(detail):
            for line in lines:
                if line.startswith("  - 佐證："):
                    st.text("▏" + line[4:])
                else:
                    st.text(line.removeprefix("- ").removeprefix("  - "))
    if data["extra"]:
        with st.expander("未納入計分的分析"):
            st.text("\n".join(data["extra"]))
    with st.expander("揭露缺失與待查事項"):
        st.caption("優先發現與改善")
        st.text("\n\n".join(data["priorities"]) or "未列出具體缺失，仍須確認證據是否充分。")
    with st.expander("改善建議"):
        st.text("\n\n".join(data["actions"]) or "本次未提供具體建議。")
    with st.expander("台灣與國際規範比較"):
        st.caption("請依報導年度核對當時有效的條文。後續修訂僅供改善參考，提及準則本身無法證明合規。")
        if not data["comparisons"]:
            st.text("缺乏可核對的比較資料。")
        for explanation, source in data["comparisons"]:
            st.text(explanation)
            if source:
                st.caption(f'{source["section"]} · {source["version"]} · {source["obligation"]}')
                st.link_button(source["title"], source["url"])
            else:
                st.caption("官方來源無法核對，法規解讀待確認。")
        st.caption(f"適用性初篩（{len(data['screening'])} 項）")
        st.text("\n".join(data["screening"]))
    if data.get("verification"):
        with st.expander("本機嚴格核對（補充）", expanded=False):
            st.text("\n".join(data["verification"]))
    with st.expander("評估限制"):
        st.text(data["limits"])
        st.caption("請對照原頁確認亂碼與數值單位。用水體積與重量須有換算依據，分組平均時數須按各組人數加權，不能直接相加。報告書確信與溫室氣體盤查查驗須分別核對範圍。")
