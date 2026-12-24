# -*- coding: utf-8 -*-
"""
易經占卜研讀儀 — Streamlit 行動網頁版 (app.py)
沿用 iching_oracle.py 核心引擎，專為手機單手操作與 Streamlit Cloud 部署設計。
"""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import streamlit as st

# ------------------------------------------------------------------------------
# 頁面基礎設定（必須為第一個 Streamlit 指令）
# ------------------------------------------------------------------------------
st.set_page_config(
    page_title="易經占卜研讀儀",
    page_icon="☯",
    layout="centered",
    initial_sidebar_state="collapsed",
)

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))


def _load_core_module():
    """優先載入 iching_oracle.py；若尚未改名則相容載入 iching_oracle-v7.py。"""
    try:
        import iching_oracle as core  # type: ignore
        return core
    except ImportError:
        v7_path = BASE_DIR / "iching_oracle-v7.py"
        if v7_path.exists():
            spec = importlib.util.spec_from_file_location("iching_oracle", v7_path)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod
        raise


core = _load_core_module()
DataManager = core.DataManager
DivinationEngine = core.DivinationEngine
DEFAULT_CONFIG = core.DEFAULT_CONFIG
LINE_POS_NAMES = core.LINE_POS_NAMES


# ------------------------------------------------------------------------------
# 玄墨鎏金古典樣式（針對手機窄螢幕優化）
# ------------------------------------------------------------------------------
def inject_custom_css() -> None:
    st.markdown(
        """
        <style>
        /* 整體玄墨背景與字體 */
        .stApp {
            background-color: #0E1117;
            color: #EAE4D3;
        }
        /* 頂部工具列半透明深墨底，避免視覺衝突 */
        header[data-testid="stHeader"] {
            background: rgba(14, 17, 23, 0.88) !important;
            backdrop-filter: blur(6px);
        }
        /* 主內容區預留足夠頂部間距，確保標題橫幅不被工具列遮蔽 */
        .stMainBlockContainer,
        div[data-testid="stMainBlockContainer"],
        section[data-testid="stMain"] .block-container,
        .block-container {
            padding-top: 5.2rem !important;
            padding-bottom: 2.5rem !important;
            max-width: 760px !important;
        }
        /* 標題橫幅 */
        .iching-banner {
            border: 1.5px solid #C88D32;
            border-radius: 10px;
            background: linear-gradient(180deg, #171A21 0%, #101318 100%);
            padding: 14px 12px 12px 12px;
            text-align: center;
            margin-top: 0.4rem;
            margin-bottom: 14px;
            box-shadow: 0 4px 14px rgba(0, 0, 0, 0.45);
        }
        .iching-bagua {
            color: #C88D32;
            font-size: 0.92rem;
            letter-spacing: 0.06em;
            margin-bottom: 6px;
            font-weight: 600;
            display: flex;
            flex-wrap: wrap;
            justify-content: center;
            align-items: center;
            gap: 2px 10px;
            line-height: 1.5;
        }
        .bagua-chip {
            white-space: nowrap;
            display: inline-block;
        }
        .iching-title {
            color: #E6B85C;
            font-size: clamp(1.18rem, 5.2vw, 1.55rem);
            font-weight: 700;
            letter-spacing: clamp(0.12em, 1.8vw, 0.28em);
            margin: 2px 0 6px 0;
            white-space: nowrap;
        }
        .iching-quote {
            color: #5EC29E;
            font-size: clamp(0.76rem, 3.2vw, 0.88rem);
            margin: 0;
            line-height: 1.5;
        }
        /* 手機直式窄螢幕專屬微調 */
        @media (max-width: 640px) {
            .stMainBlockContainer,
            div[data-testid="stMainBlockContainer"],
            section[data-testid="stMain"] .block-container,
            .block-container {
                padding-top: 4.8rem !important;
                padding-left: 0.85rem !important;
                padding-right: 0.85rem !important;
            }
            .iching-banner {
                padding: 12px 8px 10px 8px;
            }
            .iching-bagua {
                font-size: 0.82rem;
                gap: 2px 7px;
            }
        }
        /* 區塊標題 */
        .sec-title {
            color: #E6B85C;
            font-size: 1.12rem;
            font-weight: 700;
            border-bottom: 1px solid #C88D32;
            padding-bottom: 4px;
            margin: 14px 0 10px 0;
        }
        /* 卡片容器 */
        .oracle-card {
            background-color: #161A22;
            border: 1px solid #2D3340;
            border-left: 3.5px solid #E6B85C;
            border-radius: 8px;
            padding: 12px 14px;
            margin-bottom: 10px;
        }
        .oracle-card-crimson {
            border-left-color: #E05A5A;
        }
        .oracle-card-jade {
            border-left-color: #5EC29E;
        }
        .card-label {
            color: #E6B85C;
            font-weight: 700;
            font-size: 0.92rem;
            margin-bottom: 4px;
        }
        .card-label-jade {
            color: #5EC29E;
        }
        .card-label-crimson {
            color: #E05A5A;
        }
        .card-body {
            color: #EAE4D3;
            font-size: 0.96rem;
            line-height: 1.65;
        }
        /* 單手好點選的按鈕優化 */
        div.stButton > button {
            width: 100%;
            min-height: 44px;
            border-radius: 8px;
            border: 1px solid #C88D32;
            background-color: #191D26;
            color: #E6B85C;
            font-weight: 600;
            font-size: 0.95rem;
            transition: all 0.15s ease;
        }
        div.stButton > button:hover {
            border-color: #E6B85C;
            background-color: #242936;
            color: #FFF3D1;
        }
        div.stButton > button[kind="primary"] {
            background: linear-gradient(90deg, #9F6F22 0%, #C88D32 100%);
            color: #0E1117;
            border: none;
            font-weight: 700;
        }
        /* 卦象圖卡 */
        .hex-box {
            background-color: #141820;
            border: 1px solid #353B48;
            border-radius: 8px;
            padding: 10px 12px;
            text-align: center;
            margin-bottom: 8px;
        }
        .hex-box-title {
            color: #E6B85C;
            font-weight: 700;
            font-size: 1.02rem;
            margin-bottom: 6px;
        }
        .yao-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            font-family: "Noto Sans Mono", "Consolas", monospace;
            font-size: 0.88rem;
            padding: 3px 4px;
            border-bottom: 1px dashed #222733;
        }
        .yao-row:last-child {
            border-bottom: none;
        }
        .yao-moving {
            color: #E05A5A;
            font-weight: 700;
        }
        .yao-static {
            color: #E6B85C;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_banner() -> None:
    st.markdown(
        """
        <div class="iching-banner">
            <div class="iching-bagua">
                <span class="bagua-chip">☰乾</span>
                <span class="bagua-chip">☱兌</span>
                <span class="bagua-chip">☲離</span>
                <span class="bagua-chip">☳震</span>
                <span class="bagua-chip">☯</span>
                <span class="bagua-chip">☴巽</span>
                <span class="bagua-chip">☵坎</span>
                <span class="bagua-chip">☶艮</span>
                <span class="bagua-chip">☷坤</span>
            </div>
            <div class="iching-title">易 經 占 卜 研 讀 儀</div>
            <p class="iching-quote">「無思也，無為也，寂然不動，感而遂通天下之故。」</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_card(label: str, text: str, tone: str = "gold") -> None:
    card_cls = "oracle-card"
    lbl_cls = "card-label"
    if tone == "jade":
        card_cls += " oracle-card-jade"
        lbl_cls += " card-label-jade"
    elif tone == "crimson":
        card_cls += " oracle-card-crimson"
        lbl_cls += " card-label-crimson"
    safe_text = (text or "").replace("\n", "<br>")
    st.markdown(
        f"""
        <div class="{card_cls}">
            <div class="{lbl_cls}">{label}</div>
            <div class="card-body">{safe_text}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _yao_svg_bar(is_yang: bool, is_moving: bool) -> str:
    color = "#E05A5A" if is_moving else "#E6B85C"
    if is_yang:
        return (
            f'<svg width="96" height="14" viewBox="0 0 96 14">'
            f'<rect x="2" y="3" width="92" height="8" rx="2" fill="{color}"/>'
            f"</svg>"
        )
    return (
        f'<svg width="96" height="14" viewBox="0 0 96 14">'
        f'<rect x="2" y="3" width="38" height="8" rx="2" fill="{color}"/>'
        f'<rect x="56" y="3" width="38" height="8" rx="2" fill="{color}"/>'
        f"</svg>"
    )


def render_hexagram_panel(
    dm: DataManager,
    ben_hex: Dict[str, Any],
    bian_hex: Optional[Dict[str, Any]],
    hu_hex: Dict[str, Any],
    lines: List[Dict[str, Any]],
) -> None:
    has_moving = bian_hex is not None
    cols = st.columns(2 if has_moving else 1)

    with cols[0]:
        rows_html = []
        for idx in range(5, -1, -1):
            ln = lines[idx]
            is_yang = ln["value"] in (7, 9)
            is_mov = bool(ln["is_moving"])
            mark = " ○" if ln["value"] == 9 else (" ×" if ln["value"] == 6 else "")
            yao_name = ben_hex["lines"][idx]["name"]
            cls = "yao-moving" if is_mov else "yao-static"
            rows_html.append(
                f'<div class="yao-row {cls}">'
                f'<span>{LINE_POS_NAMES[idx]}({yao_name})</span>'
                f'{_yao_svg_bar(is_yang, is_mov)}'
                f'<span style="min-width:20px;text-align:right;">{mark}</span>'
                f"</div>"
            )
        st.markdown(
            f'<div class="hex-box">'
            f'<div class="hex-box-title">本卦：#{ben_hex["order"]:02d} {ben_hex["name"]} {ben_hex["symbol"]}</div>'
            f'{"".join(rows_html)}'
            f"</div>",
            unsafe_allow_html=True,
        )

    if has_moving and bian_hex is not None:
        with cols[1]:
            rows_html = []
            for idx in range(5, -1, -1):
                is_yang = bian_hex["binary"][idx] == "1"
                is_mov = bool(lines[idx]["is_moving"])
                yao_name = bian_hex["lines"][idx]["name"]
                cls = "yao-moving" if is_mov else "yao-static"
                rows_html.append(
                    f'<div class="yao-row {cls}">'
                    f'<span>{LINE_POS_NAMES[idx]}({yao_name})</span>'
                    f'{_yao_svg_bar(is_yang, False)}'
                    f'<span style="min-width:20px;text-align:right;">{"←變" if is_mov else ""}</span>'
                    f"</div>"
                )
            st.markdown(
                f'<div class="hex-box">'
                f'<div class="hex-box-title">之卦（變卦）：#{bian_hex["order"]:02d} {bian_hex["name"]} {bian_hex["symbol"]}</div>'
                f'{"".join(rows_html)}'
                f"</div>",
                unsafe_allow_html=True,
            )

    if dm.config.get("display", {}).get("show_hu_gua", True):
        st.caption(f"互卦參考：第 {hu_hex['order']} 卦 {hu_hex['name']} {hu_hex['symbol']}")


def render_full_reading(
    dm: DataManager,
    engine: DivinationEngine,
    ben_hex: Dict[str, Any],
    bian_hex: Optional[Dict[str, Any]],
    hu_hex: Dict[str, Any],
    moving_positions: List[int],
    category: Optional[str] = None,
) -> None:
    focus = engine.get_interpretation_focus(ben_hex, bian_hex, moving_positions)

    st.markdown(f'<div class="sec-title">斷卦焦點：{focus["rule_title"]}</div>', unsafe_allow_html=True)
    render_card("斷卦指引", focus["guidance"], "gold")

    ftype = focus["focus_type"]
    if ftype in ("ben_gua_ci", "both_gua_ci"):
        render_card(f"本卦【{ben_hex['name']}】卦辭", ben_hex["gua_ci"], "gold")
        if ftype == "both_gua_ci" and bian_hex:
            render_card(f"變卦【{bian_hex['name']}】卦辭", bian_hex["gua_ci"], "jade")
    elif ftype == "ben_lines":
        for pos in focus["focus_lines"]:
            ln_data = ben_hex["lines"][pos - 1]
            render_card(
                f"本卦 {ln_data['name']}（核心動爻）",
                f"{ln_data['text']}\n小象傳：{ln_data['xiao_xiang']}\n白話：{ln_data['vernacular']}",
                "crimson",
            )
    elif ftype == "bian_lines" and bian_hex:
        for pos in focus["focus_lines"]:
            ln_data = bian_hex["lines"][pos - 1]
            render_card(
                f"變卦 {ln_data['name']}（關鍵靜爻）",
                f"{ln_data['text']}\n小象傳：{ln_data['xiao_xiang']}\n白話：{ln_data['vernacular']}",
                "crimson",
            )
    elif ftype == "yong_line" and ben_hex.get("yong_line"):
        yl = ben_hex["yong_line"]
        render_card(
            yl["name"],
            f"{yl['text']}\n小象傳：{yl['xiao_xiang']}\n白話：{yl['vernacular']}",
            "crimson",
        )
    elif ftype == "bian_gua_ci" and bian_hex:
        render_card(f"變卦【{bian_hex['name']}】卦辭", bian_hex["gua_ci"], "gold")
        render_card("變卦大象傳", bian_hex["da_xiang"], "jade")

    # 本卦詳解
    st.markdown(
        f'<div class="sec-title">本卦詳解：第 {ben_hex["order"]} 卦 {ben_hex["name"]} {ben_hex["symbol"]}</div>',
        unsafe_allow_html=True,
    )
    render_card("卦辭原文", ben_hex["gua_ci"], "gold")
    if dm.config.get("display", {}).get("show_tuan_zhuan", True):
        render_card("彖傳", ben_hex["tuan_zhuan"], "gold")
    if dm.config.get("display", {}).get("show_da_xiang", True):
        render_card("大象傳", ben_hex["da_xiang"], "gold")
    render_card("整體白話", ben_hex["summary_vernacular"], "jade")

    # 問事類別建議
    cats = ben_hex.get("categories", {})
    if category and category in cats:
        st.markdown(f'<div class="sec-title">問事類別建議：【{category}】</div>', unsafe_allow_html=True)
        render_card("本卦指引", cats[category], "gold")
        if bian_hex and category in bian_hex.get("categories", {}):
            render_card(f"變卦（{bian_hex['name']}）趨勢", bian_hex["categories"][category], "jade")
    elif cats:
        with st.expander("各類事項指引總覽"):
            for k, v in cats.items():
                render_card(k, v, "jade")

    # 變卦參考
    if bian_hex:
        with st.expander(f"之卦／變卦參考：第 {bian_hex['order']} 卦 {bian_hex['name']} {bian_hex['symbol']}"):
            render_card("變卦卦辭", bian_hex["gua_ci"], "gold")
            render_card("變卦大象", bian_hex["da_xiang"], "gold")
            render_card("變卦總論", bian_hex["summary_vernacular"], "jade")

    # 個人研讀心得
    p_note = dm.get_personal_note(ben_hex["binary"])
    if p_note and (p_note.get("general_notes") or p_note.get("line_notes")):
        st.markdown('<div class="sec-title">您的個人研讀心得</div>', unsafe_allow_html=True)
        for gn in p_note.get("general_notes", []):
            ts = f"{gn['created_at']}・修:{gn['updated_at']}" if gn.get("updated_at") else gn["created_at"]
            render_card(f"全卦筆記 ({ts})", gn["content"], "gold")
        for lpos, lnotes in sorted(
            p_note.get("line_notes", {}).items(),
            key=lambda x: int(x[0]) if str(x[0]).isdigit() else 99,
        ):
            for ln in lnotes:
                ts = f"{ln['created_at']}・修:{ln['updated_at']}" if ln.get("updated_at") else ln["created_at"]
                render_card(f"第{lpos}爻筆記 ({ts})", ln["content"], "jade")


# ------------------------------------------------------------------------------
# 狀態初始化
# ------------------------------------------------------------------------------
def init_state() -> None:
    if "dm" not in st.session_state:
        st.session_state.dm = DataManager(BASE_DIR)
    if "engine" not in st.session_state:
        mix = bool(st.session_state.dm.config.get("entropy", {}).get("human_timing_mix", True))
        st.session_state.engine = DivinationEngine(human_timing_mix=mix)
    if "nav" not in st.session_state:
        st.session_state.nav = "home"
    if "div_lines" not in st.session_state:
        st.session_state.div_lines = []
    if "div_result" not in st.session_state:
        st.session_state.div_result = None
    if "study_binary" not in st.session_state:
        st.session_state.study_binary = None
    if "confirm_reset_all" not in st.session_state:
        st.session_state.confirm_reset_all = False


# ------------------------------------------------------------------------------
# 五大功能頁面
# ------------------------------------------------------------------------------
def page_home() -> None:
    st.markdown('<div class="sec-title">主選單</div>', unsafe_allow_html=True)
    if st.button("[1] 淨心起卦（靈動金錢 ／ 手動輸入 ／ 梅花易數）", type="primary"):
        st.session_state.nav = "divination"
        st.rerun()
    if st.button("[2] 研讀六十四卦與「個人心得註解」"):
        st.session_state.nav = "study"
        st.rerun()
    if st.button("[3] 占卜歷史日誌與「事後覆盤筆記」"):
        st.session_state.nav = "history"
        st.rerun()
    if st.button("[4] 系統狀態與雲端備份（匯出／還原）"):
        st.session_state.nav = "status"
        st.rerun()
    if st.button("[5] 觀象斷卦指引"):
        st.session_state.nav = "guide"
        st.rerun()


def page_divination(dm: DataManager, engine: DivinationEngine) -> None:
    if st.button("← 返回主選單"):
        st.session_state.nav = "home"
        st.rerun()

    st.markdown('<div class="sec-title">[1] 淨心起卦</div>', unsafe_allow_html=True)

    categories = dm.config.get("categories", DEFAULT_CONFIG["categories"])
    cat_choice = st.selectbox("第一步：選定問事類別", categories, index=0)
    if cat_choice == "其他自訂":
        custom_cat = st.text_input("請輸入自訂類別名稱", placeholder="例如：搬遷、考試...")
        category = custom_cat.strip() or "其他自訂"
    else:
        category = cat_choice

    question = st.text_input("想占問的具體事項（可簡述）", placeholder="靜心默念所問之事...")
    final_question = question.strip() or "（未填寫具體問題，單純觀象）"

    mode = st.radio(
        "第二步：選擇起卦方式",
        ["靈動金錢卦（逐爻點擊擲出）", "實體銅錢手動輸入", "梅花易數（數字／時間起卦）"],
        horizontal=False,
    )

    # 模式一：靈動金錢卦
    if mode.startswith("靈動金錢卦"):
        lines = st.session_state.div_lines
        step = len(lines)

        if step < 6:
            st.info(f"請靜心默念問題，依序點擊擲出第 {step + 1} 爻（{LINE_POS_NAMES[step]}），共 6 爻。")
            col_a, col_b = st.columns([3, 1])
            with col_a:
                if st.button(f"🎲 擲出第 {step + 1} 爻（{LINE_POS_NAMES[step]}）", type="primary"):
                    press_ns = time.perf_counter_ns()
                    res = engine.true_random_coin_toss(press_ns=press_ns)
                    lines.append(res)
                    if len(lines) == 6:
                        _finalize_divination(dm, engine, lines, category, final_question, "靈動金錢卦(網頁版)")
                    st.rerun()
            with col_b:
                if step > 0 and st.button("重擲"):
                    st.session_state.div_lines = []
                    st.session_state.div_result = None
                    st.rerun()

        if lines:
            st.caption("已擲出爻象（由下而上）：")
            for idx, ln in enumerate(lines):
                coins_disp = " ".join(ln.get("coins") or [])
                mov_tag = "（動爻）" if ln.get("is_moving") else ""
                st.write(f"• {LINE_POS_NAMES[idx]}：{coins_disp} → **{ln['type_name']}**{mov_tag}")

    # 模式二：實體銅錢手動輸入
    elif mode.startswith("實體銅錢"):
        opts = {
            "7｜少陽（靜，一字二背）": 7,
            "8｜少陰（靜，二字一背）": 8,
            "9｜老陽（動，三字）": 9,
            "6｜老陰（動，三背）": 6,
        }
        selected_vals: List[int] = []
        for idx in range(6):
            choice_lbl = st.selectbox(f"第 {idx + 1} 次（{LINE_POS_NAMES[idx]}）", list(opts.keys()), key=f"manual_{idx}")
            selected_vals.append(opts[choice_lbl])

        if st.button("排出卦象", type="primary"):
            lines = [engine.line_from_value(v) for v in selected_vals]
            _finalize_divination(dm, engine, lines, category, final_question, "實體銅錢手動輸入(網頁版)")
            st.rerun()

    # 模式三：梅花易數
    else:
        mh_type = st.radio("梅花取數方式", ["自訂三個數字", "依當下時間自動取數"], horizontal=True)
        if mh_type == "自訂三個數字":
            c1, c2, c3 = st.columns(3)
            with c1:
                n1 = st.number_input("上卦數", min_value=1, value=1, step=1)
            with c2:
                n2 = st.number_input("下卦數", min_value=1, value=1, step=1)
            with c3:
                n3 = st.number_input("動爻數", min_value=1, value=1, step=1)
            if st.button("依數字起卦", type="primary"):
                lines, desc = engine.meihua_from_numbers(int(n1), int(n2), int(n3))
                _finalize_divination(dm, engine, lines, category, final_question, f"梅花易數({desc})")
                st.rerun()
        else:
            if st.button("依當前時刻起卦", type="primary"):
                lines, desc = engine.meihua_from_datetime()
                _finalize_divination(dm, engine, lines, category, final_question, f"梅花易數({desc})")
                st.rerun()

    # 顯示完成後的完整解卦
    res = st.session_state.div_result
    if res:
        st.divider()
        if res.get("method_note"):
            st.caption(res["method_note"])
        ben_hex = dm.get_hexagram(res["ben_binary"])
        bian_hex = dm.get_hexagram(res["bian_binary"]) if res["bian_binary"] else None
        hu_hex = dm.get_hexagram(res["hu_binary"])
        render_hexagram_panel(dm, ben_hex, bian_hex, hu_hex, res["lines"])
        render_full_reading(dm, engine, ben_hex, bian_hex, hu_hex, res["moving_positions"], res["category"])

        st.markdown('<div class="sec-title">當下補充個人研讀心得</div>', unsafe_allow_html=True)
        quick_note = st.text_area("寫下您對此卦的靈感或體會（選填）", key="quick_div_note")
        col_s1, col_s2 = st.columns(2)
        with col_s1:
            if st.button("儲存此卦心得"):
                if quick_note.strip():
                    dm.add_or_update_personal_note(ben_hex["binary"], ben_hex["name"], quick_note.strip())
                    st.success("已儲存至個人心得庫！")
                else:
                    st.warning("請先輸入心得內容。")
        with col_s2:
            if st.button("開始新一輪起卦"):
                st.session_state.div_lines = []
                st.session_state.div_result = None
                st.rerun()


def _finalize_divination(
    dm: DataManager,
    engine: DivinationEngine,
    lines: List[Dict[str, Any]],
    category: str,
    question: str,
    method: str,
) -> None:
    calc = engine.compute_hexagrams(lines)
    ben_hex = dm.get_hexagram(calc["ben_binary"])
    bian_hex = dm.get_hexagram(calc["bian_binary"]) if calc["has_change"] else None
    hu_hex = dm.get_hexagram(calc["hu_binary"])

    record = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "category": category,
        "question": question,
        "method": method,
        "line_values": [ln["value"] for ln in lines],
        "moving_positions": calc["moving_positions"],
        "ben_gua": {"order": ben_hex["order"], "name": ben_hex["name"], "binary": ben_hex["binary"]},
        "bian_gua": (
            {"order": bian_hex["order"], "name": bian_hex["name"], "binary": bian_hex["binary"]}
            if bian_hex else None
        ),
        "hu_gua": {"order": hu_hex["order"], "name": hu_hex["name"], "binary": hu_hex["binary"]},
        "reviews": [],
    }
    dm.append_history(record)
    st.session_state.div_result = {
        "lines": lines,
        "ben_binary": calc["ben_binary"],
        "bian_binary": calc["bian_binary"] if calc["has_change"] else None,
        "hu_binary": calc["hu_binary"],
        "moving_positions": calc["moving_positions"],
        "category": category,
        "method_note": f"起卦方式：{method}（已自動存檔）",
    }


def page_study(dm: DataManager, engine: DivinationEngine) -> None:
    if st.button("← 返回主選單"):
        st.session_state.nav = "home"
        st.rerun()

    st.markdown('<div class="sec-title">[2] 研讀六十四卦與個人心得</div>', unsafe_allow_html=True)

    annotated = dm.list_annotated_hexagrams()
    tab_search, tab_notes = st.tabs([
        "🔍 搜尋／點選卦象",
        f"📝 已有個人心得清單 ({len(annotated)})",
    ])

    with tab_search:
        kw = st.text_input("輸入卦序（1~64）或卦名關鍵字（例如：乾、豫、水雷屯）", key="study_kw")
        all_hexes = [dm.hexagrams_by_order[i] for i in sorted(dm.hexagrams_by_order.keys())]
        if kw.strip():
            matches = dm.search_hexagram(kw.strip())
        else:
            matches = all_hexes

        if matches:
            options = {f"第 {h['order']:02d} 卦 {h['name']} {h['symbol']}": h["binary"] for h in matches}
            chosen_label = st.selectbox("選擇要研讀的卦象", list(options.keys()))
            if st.button("開啟此卦詳解與心得管理", type="primary"):
                st.session_state.study_binary = options[chosen_label]
                st.rerun()
        else:
            st.warning("找不到相符的卦象。")

    with tab_notes:
        if not annotated:
            st.info("目前尚未寫入任何個人研讀心得。")
        else:
            for item in annotated:
                if "hex" in item and isinstance(item["hex"], dict):
                    h_order = item["hex"].get("order", 999)
                    h_name = item["hex"].get("name", "未知卦")
                    h_symbol = item["hex"].get("symbol", "")
                    h_binary = item["hex"].get("binary", "")
                else:
                    h_order = item.get("order", 999)
                    h_name = item.get("name", "未知卦")
                    h_symbol = item.get("symbol", "")
                    h_binary = item.get("binary", "")
                preview = item.get("preview") or item.get("latest_preview") or ""
                if len(preview) > 32:
                    preview = preview[:32] + "…"
                order_str = f"{h_order:02d}" if isinstance(h_order, int) else str(h_order)
                label = (
                    f"#{order_str} {h_name} {h_symbol} ｜ "
                    f"全卦 {item.get('general_count', 0)} 則・爻位 {item.get('line_count', 0)} 則"
                )
                if st.button(f"{label}\n摘要：{preview}", key=f"ann_{h_binary}"):
                    st.session_state.study_binary = h_binary
                    st.rerun()

    # 顯示選中的卦象詳解與心得管理
    target_bin = st.session_state.study_binary
    if target_bin and target_bin in dm.hexagrams:
        st.divider()
        target = dm.get_hexagram(target_bin)
        static_lines = [engine.line_from_value(7 if b == "1" else 8) for b in target["binary"]]
        hu_hex = dm.get_hexagram(target["binary"][1:4] + target["binary"][2:5])

        render_hexagram_panel(dm, target, None, hu_hex, static_lines)
        render_full_reading(dm, engine, target, None, hu_hex, [], category=None)

        with st.expander("展開全卦六爻明細（原文與白話）"):
            for ln in target["lines"]:
                render_card(
                    ln["name"],
                    f"原文：{ln['text']}\n小象傳：{ln['xiao_xiang']}\n白話：{ln['vernacular']}",
                    "gold",
                )

        # 個人心得管理（新增 / 修改 / 刪除）
        notes_flat = dm.list_personal_notes_flat(target["binary"])
        st.markdown(
            f'<div class="sec-title">【{target["name"]}】個人心得管理（共 {len(notes_flat)} 則）</div>',
            unsafe_allow_html=True,
        )

        # 新增心得
        with st.expander("➕ 新增個人心得", expanded=(len(notes_flat) == 0)):
            pos_options = ["全卦心得"] + [f"第 {i} 爻（{LINE_POS_NAMES[i - 1]}）" for i in range(1, 7)]
            pos_sel = st.selectbox("註記範圍", pos_options, key="new_note_pos")
            new_content = st.text_area("輸入心得內容", key="new_note_text")
            if st.button("儲存新心得", type="primary"):
                if new_content.strip():
                    pos_idx = pos_options.index(pos_sel)
                    line_pos = None if pos_idx == 0 else pos_idx
                    dm.add_or_update_personal_note(target["binary"], target["name"], new_content.strip(), line_pos=line_pos)
                    st.success("已成功儲存至個人心得庫！")
                    st.rerun()
                else:
                    st.warning("內容不可為空白。")

        # 修改 / 刪除既有心得
        for i, item in enumerate(notes_flat):
            ts = f"{item['created_at']}・修:{item['updated_at']}" if item.get("updated_at") else item["created_at"]
            with st.expander(f"[{i + 1}] {item['label']} ({ts})"):
                edited = st.text_area("編輯內容", value=item["content"], key=f"edit_{target['binary']}_{i}")
                c_save, c_del = st.columns(2)
                with c_save:
                    if st.button("儲存修改", key=f"save_edit_{target['binary']}_{i}"):
                        if edited.strip():
                            dm.edit_personal_note(
                                target["binary"], item["scope"], item["line_key"], item["idx"], edited.strip()
                            )
                            st.success("已更新心得內容！")
                            st.rerun()
                with c_del:
                    if st.button("刪除此則心得", key=f"del_note_{target['binary']}_{i}"):
                        dm.delete_personal_note(
                            target["binary"], item["scope"], item["line_key"], item["idx"]
                        )
                        st.success("已刪除該則心得。")
                        st.rerun()


def page_history(dm: DataManager, engine: DivinationEngine) -> None:
    if st.button("← 返回主選單"):
        st.session_state.nav = "home"
        st.rerun()

    st.markdown('<div class="sec-title">[3] 占卜歷史日誌與覆盤</div>', unsafe_allow_html=True)

    if not dm.history:
        st.info("目前尚無任何占卜紀錄。")
        return

    all_cats = ["全部"] + sorted({r.get("category", "未分類") for r in dm.history})
    cat_filter = st.selectbox("依問事類別篩選", all_cats)

    indices = [
        i for i in range(len(dm.history) - 1, -1, -1)
        if cat_filter == "全部" or dm.history[i].get("category") == cat_filter
    ]

    st.caption(f"顯示 {len(indices)} 筆紀錄（由新到舊）")

    for idx in indices:
        rec = dm.history[idx]
        ben = rec["ben_gua"]
        bian = rec.get("bian_gua")
        bian_str = f" ➔ #{bian.get('order', '?')} {bian['name']}" if bian else "（靜卦）"
        title = f"#{idx + 1}｜{rec['timestamp']}｜{rec['category']}｜#{ben.get('order', '?')} {ben['name']}{bian_str}"

        with st.expander(title):
            st.write(f"**問題：** {rec['question']}")
            st.write(f"**方式：** {rec.get('method', '未記錄')}")
            reviews = rec.get("reviews", [])
            if reviews:
                for rv in reviews:
                    render_card(f"覆盤 ({rv['reviewed_at']})", rv["note"], "jade")

            # 補寫覆盤
            rev_input = st.text_input("補寫事後覆盤筆記", key=f"rev_in_{idx}")
            c1, c2, c3 = st.columns(3)
            with c1:
                if st.button("儲存覆盤", key=f"rev_btn_{idx}"):
                    if rev_input.strip():
                        dm.update_history_review(idx, rev_input.strip())
                        st.success("覆盤已存檔！")
                        st.rerun()
            with c2:
                show_replay = st.checkbox("重現排盤", key=f"rep_chk_{idx}")
            with c3:
                if st.button("刪除此筆", key=f"del_hist_{idx}"):
                    dm.delete_history(idx)
                    st.success("已刪除此筆紀錄。")
                    st.rerun()

            if show_replay:
                line_values = rec.get("line_values")
                if line_values and len(line_values) == 6:
                    lines = [engine.line_from_value(v) for v in line_values]
                else:
                    ben_bin = ben["binary"]
                    mov_set = set(rec.get("moving_positions", []))
                    lines = [
                        engine.line_from_value(
                            (9 if bit == "1" else 6) if pos in mov_set else (7 if bit == "1" else 8)
                        )
                        for pos, bit in enumerate(ben_bin, start=1)
                    ]
                calc = engine.compute_hexagrams(lines)
                b_hex = dm.get_hexagram(calc["ben_binary"])
                bi_hex = dm.get_hexagram(calc["bian_binary"]) if calc["has_change"] else None
                h_hex = dm.get_hexagram(calc["hu_binary"])
                render_hexagram_panel(dm, b_hex, bi_hex, h_hex, lines)
                render_full_reading(dm, engine, b_hex, bi_hex, h_hex, calc["moving_positions"], rec.get("category"))

    st.divider()
    with st.expander("⚠️ 清空全部占卜歷史（重置前會自動備份）"):
        st.warning("此操作會清空目前所有歷史紀錄，並自動建立備份檔案於 backup 資料夾。")
        if st.button("確認清空全部歷史紀錄"):
            bk = dm.reset_history()
            st.success(f"已重置歷史紀錄！備份檔：{bk.name if bk else '無'}")
            st.rerun()


def page_status_and_backup(dm: DataManager) -> None:
    if st.button("← 返回主選單"):
        st.session_state.nav = "home"
        st.rerun()

    st.markdown('<div class="sec-title">[4] 系統狀態與雲端備份</div>', unsafe_allow_html=True)

    schema_ver = dm.iching_raw.get("schema_version", "未知")
    p_count = len(dm.personal_notes.get("notes_by_binary", {}))
    h_count = len(dm.history)

    c1, c2, c3 = st.columns(3)
    c1.metric("核心卦象", f"{len(dm.hexagrams)} 卦")
    c2.metric("個人心得", f"{p_count} 卦")
    c3.metric("占卜歷史", f"{h_count} 筆")
    st.caption(f"資料庫 Schema 版本：v{schema_ver}")

    # 方案 A：一鍵匯出 / 匯入備份
    st.markdown('<div class="sec-title">雲端資料備份與還原（方案 A）</div>', unsafe_allow_html=True)
    st.info(
        "若部署於 Streamlit Cloud 免費空間，網頁休眠或重新部署後，暫存區的新增紀錄會還原為 GitHub 上的檔案。"
        "建議隨時點下方按鈕將「個人心得」與「占卜歷史」下載到手機保存，需要時再上傳還原。"
    )

    col_dl1, col_dl2 = st.columns(2)
    with col_dl1:
        personal_json = json.dumps(dm.personal_notes, ensure_ascii=False, indent=2)
        st.download_button(
            "⬇️ 匯出個人心得 (JSON)",
            data=personal_json.encode("utf-8"),
            file_name=f"iching_personal_{datetime.now().strftime('%Y%m%d')}.json",
            mime="application/json",
            use_container_width=True,
        )
    with col_dl2:
        history_json = json.dumps(dm.history, ensure_ascii=False, indent=2)
        st.download_button(
            "⬇️ 匯出占卜歷史 (JSON)",
            data=history_json.encode("utf-8"),
            file_name=f"divination_history_{datetime.now().strftime('%Y%m%d')}.json",
            mime="application/json",
            use_container_width=True,
        )

    st.markdown("**⬆️ 上傳備份檔還原**")
    up_personal = st.file_uploader("還原個人心得 (iching_personal.json)", type=["json"], key="up_personal")
    if up_personal is not None and st.button("套用還原個人心得"):
        try:
            loaded = json.loads(up_personal.read().decode("utf-8"))
            if isinstance(loaded, dict) and "notes_by_binary" in loaded:
                dm.personal_notes = loaded
                dm.save_personal_notes()
                st.success("已成功還原個人心得！")
                st.rerun()
            else:
                st.error("檔案格式不符（缺少 notes_by_binary 欄位）。")
        except Exception as exc:
            st.error(f"讀取失敗：{exc}")

    up_history = st.file_uploader("還原占卜歷史 (divination_history.json)", type=["json"], key="up_history")
    if up_history is not None and st.button("套用還原占卜歷史"):
        try:
            loaded = json.loads(up_history.read().decode("utf-8"))
            if isinstance(loaded, list):
                dm.history = loaded
                with open(dm.history_path, "w", encoding="utf-8") as f:
                    json.dump(dm.history, f, ensure_ascii=False, indent=2)
                st.success("已成功還原占卜歷史！")
                st.rerun()
            else:
                st.error("檔案格式不符（須為 JSON 陣列）。")
        except Exception as exc:
            st.error(f"讀取失敗：{exc}")


def page_guide() -> None:
    if st.button("← 返回主選單"):
        st.session_state.nav = "home"
        st.rerun()

    st.markdown('<div class="sec-title">[5] 觀象斷卦指引</div>', unsafe_allow_html=True)

    with st.expander("基礎篇（一）：八卦卦象、卦名與象徵（含注音與口訣）", expanded=True):
        render_card(
            "八卦取象口訣",
            "乾三連（ㄑㄧㄢˊ），坤六斷（ㄎㄨㄣ）；震仰盂（ㄓㄣˋ），艮覆碗（ㄍㄣˋ）；\n"
            "離中虛（ㄌㄧˊ），坎中滿（ㄎㄢˇ）；兌上缺（ㄉㄨㄟˋ），巽下斷（ㄒㄩㄣˋ）。",
            "jade",
        )
        bagua_list = [
            ("☰ 乾（ㄑㄧㄢˊ）", "象徵「天」｜五行：金｜人倫：父。純陽剛健，代表開創、主導與剛毅不息。"),
            ("☱ 兌（ㄉㄨㄟˋ）", "象徵「澤」｜五行：金｜人倫：少女。上缺開口，代表喜悅、溝通與口舌表達。"),
            ("☲ 離（ㄌㄧˊ）", "象徵「火」｜五行：火｜人倫：中女。中虛外明，代表光明、美麗與依附文明。"),
            ("☳ 震（ㄓㄣˋ）", "象徵「雷」｜五行：木｜人倫：長男。一陽動於下，代表震動、啟發與果斷行動。"),
            ("☴ 巽（ㄒㄩㄣˋ）", "象徵「風」｜五行：木｜人倫：長女。一陰伏於下，代表謙順、滲透與無孔不入。"),
            ("☵ 坎（ㄎㄢˇ）", "象徵「水」｜五行：水｜人倫：中男。中滿險陷，代表流動、險難與深沉智慧。"),
            ("☶ 艮（ㄍㄣˋ）", "象徵「山」｜五行：土｜人倫：少男。一陽止於上，代表靜止、界線與沉穩守成。"),
            ("☷ 坤（ㄎㄨㄣ）", "象徵「地」｜五行：土｜人倫：母。純陰柔順，代表承載、包容與厚德滋養。"),
        ]
        for lbl, desc in bagua_list:
            render_card(lbl, desc, "gold")

    with st.expander("基礎篇（二）：金錢卦三枚正反（少陰、少陽、老陰、老陽）"):
        render_card(
            "起卦約定與投擲方式",
            "準備三枚相同硬幣，先約定哪一面為「陽」（常見為有字／幣值面）、哪一面為「陰」（圖案面）。\n"
            "雙手捧幣默念所問之事，由下往上連擲 6 次（第 1 擲為初爻，第 6 擲為上爻）。",
            "jade",
        )
        coin_rules = [
            ("少陽（數值 7｜記號 —｜機率 3/8）", "【1 個陽、2 個陰】（古稱「單」）。屬於靜爻，排變卦時維持陽爻不變。", "gold"),
            ("少陰（數值 8｜記號 - -｜機率 3/8）", "【2 個陽、1 個陰】（古稱「拆」）。屬於靜爻，排變卦時維持陰爻不變。", "gold"),
            ("老陽（數值 9｜記號 — ○｜機率 1/8）", "【3 個都是陽】（古稱「重」）。陽極變陰，屬於動爻，排變卦時會翻轉成陰爻。", "crimson"),
            ("老陰（數值 6｜記號 - - ×｜機率 1/8）", "【3 個都是陰】（古稱「交」）。陰極變陽，屬於動爻，排變卦時會翻轉成陽爻。", "crimson"),
        ]
        for lbl, desc, tone in coin_rules:
            render_card(lbl, desc, tone)
        render_card(
            "口訣速記與古法補充",
            "「三枚相同就是老（動爻），兩同一異就是少（靜爻）；少不變、老必變。」\n"
            "（註：古籍亦有一派以銅錢光面為陽、字面為陰，實務上只要起卦前選定並維持一致即可。）",
            "jade",
        )

    with st.expander("基礎篇（三）：六爻爻名組合安排（初二三四五上 × 九六）"):
        render_card(
            "組合規則",
            "六爻由下往上數，位置依序為「初、二、三、四、五、上」；陽爻（—）統一稱「九」，陰爻（- -）統一稱「六」。",
            "gold",
        )
        render_card(
            "書寫語序",
            "頭尾順讀（位置在前）：初九、初六、上九、上六；\n"
            "中間倒讀（陰陽在前）：九二、六二、九三、六三、九四、六四、九五、六五。",
            "jade",
        )
        render_card(
            "為何用九六，不用七八？",
            "在揲蓍與金錢卦所得的四個數（6 老陰、7 少陽、8 少陰、9 老陽）中，七與八是不變的靜爻，只有九與六是會變動的動爻。\n"
            "《周易》「以變為占」，因此經文統一取「九」代表陽爻、「六」代表陰爻（並非代表該爻一定是本次的動爻）。",
            "gold",
        )

    with st.expander("一、本卦、互卦、之卦（變卦）與錯綜卦定位"):
        render_card("本卦（現況）", "代表問事當下的起始狀態、眼前處境與根本架構，在古占法亦稱為「貞」。", "gold")
        render_card("互卦（過程）", "取本卦二三四爻為下卦、三四五爻為上卦，象徵事情發展中段、隱而不顯的內部牽動與潛在變數。", "gold")
        render_card("之卦（變卦／趨勢）", "本卦動爻陰陽轉化後形成的新卦，代表事態演變的最終走向、結果或環境轉折，在古占法亦稱為「悔」。", "jade")
        render_card("錯卦（旁通／盲區）", "六爻陰陽全部反轉，用以檢視事物的對立面、潛在風險或自己未察覺的盲區。", "jade")
        render_card("綜卦（覆卦／換位）", "將原卦上下倒置（一百八十度翻轉），代表站在對方或旁觀者的立場換位思考。", "jade")

    with st.expander("二、動爻多寡判讀規則（朱熹《易學啟蒙》變占法）"):
        rules = [
            ("零爻動（靜卦）", "專看【本卦卦辭】與【本卦大象傳】，代表情勢穩定、暫無劇烈轉折。"),
            ("一爻動", "專看【本卦該動爻爻辭】與【小象傳】，變卦僅作趨勢背景參考。"),
            ("兩爻動", "以【本卦兩動爻爻辭】為主，其中又以「較上位」的動爻為主要核心，下位動爻為輔。"),
            ("三爻動", "同時參照【本卦卦辭】與【變卦卦辭】（本卦為貞、變卦為悔），看重兩者之間的轉折張力。"),
            ("四爻動", "重心轉向未來趨勢，改看【變卦中兩個不動之爻】的爻辭，並以「較下位」的不動爻為主。"),
            ("五爻動", "專看【變卦中唯一不動的那一爻】爻辭，說明大勢已成，關鍵在於僅存的變數。"),
            ("六爻全動", "乾卦看「用九」、坤卦看「用六」；其餘六十二卦直接以【變卦卦辭】與大象傳為主。"),
        ]
        for lbl, desc in rules:
            render_card(lbl, desc, "gold")

    with st.expander("三、內外卦（貞悔）與六爻位階含義（初爻至上爻）"):
        render_card("下卦（初～三爻）", "稱為「內卦」或「貞」，多指問事者自身、內部團隊、主觀準備或事情的前半段。", "jade")
        render_card("上卦（四～上爻）", "稱為「外卦」或「悔」，多指外部環境、對手、合作方或事情的後半段發展。", "jade")
        positions = [
            ("初爻（萌芽潛藏）", "事情剛起步，根基尚淺，宜潛修蓄力、審慎觀察，不宜躁進。"),
            ("二爻（中正根基）", "居內卦之中，常代表行事踏實、內部資源穩固，多有良助之象。"),
            ("三爻（過渡險關）", "居內卦之頂、將出未出，處於內外交替的轉折點，易多憂懼或遇阻力。"),
            ("四爻（近君輔佐）", "剛進入外卦，地位雖高卻臨近主位，須格外注意進退分寸與協調合作。"),
            ("五爻（尊位核心）", "居外卦之中，代表決策中心、主導權與最關鍵的資源發力點。"),
            ("上爻（物極必反）", "處全卦最頂端，事情已達高點或尾聲，須防盛極而衰、過猶不及。"),
        ]
        for lbl, desc in positions:
            render_card(lbl, desc, "gold")

    with st.expander("四、梅花易數「體用生剋」速查表"):
        render_card("體卦與用卦區分", "在梅花易數中，「沒有動爻」的那一卦為【體卦】（代表自己）；「有動爻」的那一卦為【用卦】（代表所問之事或外部人事）。", "gold")
        relations = [
            ("用生體（大吉）", "外部環境主動滋養自己，主有進益、貴人相助、事半功倍。"),
            ("體用比和（順遂）", "體卦與用卦五行相同，主雙方契合、步調一致，謀事順暢。"),
            ("體剋用（可成）", "自己能夠掌控局面並克服阻礙，主事情可成，但需要主動出力。"),
            ("體生用（耗損）", "自己持續付出心力或資源去支應外事，主有消耗、進展較緩。"),
            ("用剋體（不利）", "外在壓力或對手強過自己，主阻礙較大，宜守成避險、靜待時機。"),
        ]
        for lbl, desc in relations:
            render_card(lbl, desc, "jade")


# ------------------------------------------------------------------------------
# 主程式進入點
# ------------------------------------------------------------------------------
def main() -> None:
    inject_custom_css()
    render_banner()
    init_state()

    dm: DataManager = st.session_state.dm
    engine: DivinationEngine = st.session_state.engine
    nav = st.session_state.nav

    if nav == "home":
        page_home()
    elif nav == "divination":
        page_divination(dm, engine)
    elif nav == "study":
        page_study(dm, engine)
    elif nav == "history":
        page_history(dm, engine)
    elif nav == "status":
        page_status_and_backup(dm)
    elif nav == "guide":
        page_guide()
    else:
        page_home()


if __name__ == "__main__":
    main()
