import streamlit as st


def fields(values):
    st.table([{"欄位":str(k),"內容":str(v) if v is not None and v != "" else "待確認"} for k,v in values.items()])


def finding(row):
    st.subheader(f"{row['ID']}　{row['查核項目']}")
    fields({k:row[k] for k in ("狀態","規範","條文","適用性說明","原因","改善與證據要求")})
    if row["引文"]:
        st.table([{"文件位置":loc,"原文":quote} for loc,quote in row["引文"]])
    else:
        st.caption("此項沒有可引用的文件片段。")
    st.link_button("查看官方條文",row["官方來源"])
    with st.expander("版本、證據限制與規範比較"):
        fields({k:row[k] for k in ("版本","生效","證據程度","比較","限制")})
        st.link_button("比較來源",row["比較來源"])
