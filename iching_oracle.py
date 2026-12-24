#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
《周易》專屬卜卦系統 (I Ching Oracle System)
==================================================
架構設計（四層分離，便於維護與擴充）：
  1. DataManager    - 設定檔、64卦資料庫、個人心得庫、占卜歷史日誌讀寫
  2. VisualEngine   - 古典玄墨鎏金視覺排版、ANSI 色彩與終端機動畫引擎
  3. DivinationEngine - 真隨機金錢卦、手動輸入實測、梅花易數與排盤/變卦/互卦演算法
  4. OracleApp      - 互動式主流程、研讀與新增個人心得、歷史覆盤功能

僅使用 Python 內建標準函式庫，無須安裝任何第三方套件。
"""

import hashlib
import json
import os
import secrets
import sys
import textwrap
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# ==============================================================================
# 常數與古典易學對照表
# ==============================================================================

# 先天八卦數字對照（用於梅花易數）：1乾、2兌、3離、4震、5巽、6坎、7艮、8坤
# 二進位順序皆為「由下往上」（初爻 -> 二爻 -> 三爻）
TRIGRAM_BY_NUM: Dict[int, Dict[str, str]] = {
    1: {"name": "乾", "nature": "天", "symbol": "☰", "binary": "111"},
    2: {"name": "兌", "nature": "澤", "symbol": "☱", "binary": "110"},
    3: {"name": "離", "nature": "火", "symbol": "☲", "binary": "101"},
    4: {"name": "震", "nature": "雷", "symbol": "☳", "binary": "100"},
    5: {"name": "巽", "nature": "風", "symbol": "☴", "binary": "011"},
    6: {"name": "坎", "nature": "水", "symbol": "☵", "binary": "010"},
    7: {"name": "艮", "nature": "山", "symbol": "☶", "binary": "001"},
    8: {"name": "坤", "nature": "地", "symbol": "☷", "binary": "000"},
}

TRIGRAM_BY_BINARY: Dict[str, Dict[str, str]] = {
    v["binary"]: {**v, "num": str(k)} for k, v in TRIGRAM_BY_NUM.items()
}

LINE_POS_NAMES = ["初爻", "二爻", "三爻", "四爻", "五爻", "上爻"]

# 十二地支（用於時間起卦換算時辰）
EARTHLY_BRANCHES = [
    ("子時", 1), ("丑時", 2), ("寅時", 3), ("卯時", 4),
    ("辰時", 5), ("巳時", 6), ("午時", 7), ("未時", 8),
    ("申時", 9), ("酉時", 10), ("戌時", 11), ("亥時", 12),
]

DEFAULT_CONFIG: Dict[str, Any] = {
    "version": "1.0.0",
    "categories": [
        "事業發展", "投資理財", "感情人際", "重大決策",
        "專案合作", "學業進修", "健康運勢", "其他自訂",
    ],
    "animation": {
        "enabled": True,
        "speed": "normal",
        "taiji_spins": 6,
        "coin_flips": 5,
    },
    "display": {
        "use_colors": True,
        "show_hu_gua": True,
        "show_tuan_zhuan": True,
        "show_da_xiang": True,
        "box_width": 72,
    },
    "entropy": {
        "human_timing_mix": True,
    },
    "paths": {
        "iching_data": "data/iching_data.json",
        "personal_notes": "data/iching_personal.json",
        "history_log": "logs/divination_history.json",
    },
}


# ==============================================================================
# 模組 1：設定與資料庫管理 (DataManager)
# ==============================================================================

class DataManager:
    """負責管理 config.json、64卦核心資料庫、個人心得庫與占卜歷史日誌。"""

    def __init__(self, base_dir: Optional[Path] = None) -> None:
        self.base_dir = Path(base_dir) if base_dir else Path(__file__).resolve().parent
        self.config_path = self.base_dir / "config.json"
        self.config: Dict[str, Any] = self._load_or_create_config()

        paths = self.config.get("paths", {})
        self.data_path = self.base_dir / paths.get("iching_data", "data/iching_data.json")
        self.personal_path = self.base_dir / paths.get("personal_notes", "data/iching_personal.json")
        self.history_path = self.base_dir / paths.get("history_log", "logs/divination_history.json")
        self.backup_dir = self.base_dir / "backup"

        self._ensure_directories()
        self.iching_raw: Dict[str, Any] = {}
        self.hexagrams: Dict[str, Dict[str, Any]] = {}
        self.hexagrams_by_order: Dict[int, Dict[str, Any]] = {}
        self.personal_notes: Dict[str, Any] = self._load_or_create_personal()
        self.history: List[Dict[str, Any]] = self._load_or_create_history()

        self.load_iching_data()

    def _ensure_directories(self) -> None:
        for folder in ["data", "logs", "backup"]:
            (self.base_dir / folder).mkdir(parents=True, exist_ok=True)
        self.personal_path.parent.mkdir(parents=True, exist_ok=True)
        self.history_path.parent.mkdir(parents=True, exist_ok=True)

    def _load_or_create_config(self) -> Dict[str, Any]:
        if self.config_path.exists():
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                merged = json.loads(json.dumps(DEFAULT_CONFIG))
                for key, val in loaded.items():
                    if isinstance(val, dict) and isinstance(merged.get(key), dict):
                        merged[key].update(val)
                    else:
                        merged[key] = val
                return merged
            except (json.JSONDecodeError, OSError):
                pass
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
        return json.loads(json.dumps(DEFAULT_CONFIG))

    def load_iching_data(self) -> None:
        if not self.data_path.exists():
            raise FileNotFoundError(
                f"找不到 64 卦資料庫檔案：{self.data_path}\n"
                f"請確認已將 iching_data.json 放入 {self.data_path.parent} 資料夾中。"
            )
        with open(self.data_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.iching_raw = data
        if "hexagrams_by_binary" in data:
            self.hexagrams = data["hexagrams_by_binary"]
        else:
            self.hexagrams = data

        self.hexagrams_by_order = {
            int(h["order"]): h for h in self.hexagrams.values() if "order" in h
        }

    def _load_or_create_personal(self) -> Dict[str, Any]:
        if self.personal_path.exists():
            try:
                with open(self.personal_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return data
            except (json.JSONDecodeError, OSError):
                pass
        default_personal = {
            "description": "個人《周易》研讀心得與專屬註解（與標準資料庫分離，升級主庫時不受影響）",
            "notes_by_binary": {},
        }
        with open(self.personal_path, "w", encoding="utf-8") as f:
            json.dump(default_personal, f, ensure_ascii=False, indent=2)
        return default_personal

    def save_personal_notes(self) -> None:
        with open(self.personal_path, "w", encoding="utf-8") as f:
            json.dump(self.personal_notes, f, ensure_ascii=False, indent=2)

    def get_personal_note(self, binary: str) -> Dict[str, Any]:
        return self.personal_notes.get("notes_by_binary", {}).get(binary, {})

    def add_or_update_personal_note(
        self,
        binary: str,
        hex_name: str,
        note_text: str,
        line_pos: Optional[int] = None,
    ) -> None:
        notes_map = self.personal_notes.setdefault("notes_by_binary", {})
        entry = notes_map.setdefault(
            binary,
            {"hexagram_name": hex_name, "general_notes": [], "line_notes": {}},
        )
        entry["hexagram_name"] = hex_name
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

        if line_pos is None:
            entry.setdefault("general_notes", []).append(
                {"created_at": timestamp, "content": note_text}
            )
        else:
            line_key = str(line_pos)
            entry.setdefault("line_notes", {}).setdefault(line_key, []).append(
                {"created_at": timestamp, "content": note_text}
            )
        self.save_personal_notes()

    def list_personal_notes_flat(self, binary: str) -> List[Dict[str, Any]]:
        """將指定卦象的全卦筆記與各爻筆記展開為可編號選取的清單。"""
        entry = self.get_personal_note(binary)
        if not entry:
            return []
        items: List[Dict[str, Any]] = []
        for idx, gn in enumerate(entry.get("general_notes", [])):
            items.append({
                "scope": "general",
                "line_key": None,
                "idx": idx,
                "label": "全卦筆記",
                "created_at": gn.get("created_at", ""),
                "updated_at": gn.get("updated_at"),
                "content": gn.get("content", ""),
            })
        line_notes = entry.get("line_notes", {})
        for lkey in sorted(line_notes.keys(), key=lambda x: int(x) if str(x).isdigit() else 99):
            for idx, ln in enumerate(line_notes[lkey]):
                items.append({
                    "scope": "line",
                    "line_key": str(lkey),
                    "idx": idx,
                    "label": f"第{lkey}爻筆記",
                    "created_at": ln.get("created_at", ""),
                    "updated_at": ln.get("updated_at"),
                    "content": ln.get("content", ""),
                })
        return items

    def edit_personal_note(
        self,
        binary: str,
        scope: str,
        line_key: Optional[str],
        idx: int,
        new_content: str,
    ) -> bool:
        notes_map = self.personal_notes.get("notes_by_binary", {})
        entry = notes_map.get(binary)
        if not entry:
            return False
        ts = datetime.now().strftime("%Y-%m-%d %H:%M")
        if scope == "general":
            glist = entry.get("general_notes", [])
            if 0 <= idx < len(glist):
                glist[idx]["content"] = new_content
                glist[idx]["updated_at"] = ts
                self.save_personal_notes()
                return True
        elif scope == "line" and line_key is not None:
            llist = entry.get("line_notes", {}).get(str(line_key), [])
            if 0 <= idx < len(llist):
                llist[idx]["content"] = new_content
                llist[idx]["updated_at"] = ts
                self.save_personal_notes()
                return True
        return False

    def delete_personal_note(
        self,
        binary: str,
        scope: str,
        line_key: Optional[str],
        idx: int,
    ) -> bool:
        notes_map = self.personal_notes.get("notes_by_binary", {})
        entry = notes_map.get(binary)
        if not entry:
            return False
        removed = False
        if scope == "general":
            glist = entry.get("general_notes", [])
            if 0 <= idx < len(glist):
                glist.pop(idx)
                removed = True
        elif scope == "line" and line_key is not None:
            lmap = entry.get("line_notes", {})
            llist = lmap.get(str(line_key), [])
            if 0 <= idx < len(llist):
                llist.pop(idx)
                if not llist:
                    del lmap[str(line_key)]
                removed = True
        if removed:
            if not entry.get("general_notes") and not entry.get("line_notes"):
                del notes_map[binary]
            self.save_personal_notes()
        return removed

    def list_annotated_hexagrams(self) -> List[Dict[str, Any]]:
        """列出所有已有個人心得註解的卦象（依卦序 1~64 排列）。"""
        notes_map = self.personal_notes.get("notes_by_binary", {})
        annotated: List[Dict[str, Any]] = []
        for binary, entry in notes_map.items():
            g_notes = entry.get("general_notes", [])
            l_notes = entry.get("line_notes", {})
            l_count = sum(len(v) for v in l_notes.values())
            total_count = len(g_notes) + l_count
            if total_count == 0:
                continue
            hex_info = self.hexagrams.get(binary, {})
            order = hex_info.get("order", 999)
            name = hex_info.get("name", entry.get("hexagram_name", "未知卦"))
            symbol = hex_info.get("symbol", "")
            preview = ""
            if g_notes:
                preview = g_notes[-1].get("content", "")
            else:
                for lk in sorted(l_notes.keys(), key=lambda x: int(x) if str(x).isdigit() else 99):
                    if l_notes[lk]:
                        preview = f"第{lk}爻：{l_notes[lk][-1].get('content', '')}"
                        break
            if len(preview) > 28:
                preview = preview[:28] + "…"
            annotated.append({
                "order": order,
                "name": name,
                "symbol": symbol,
                "binary": binary,
                "general_count": len(g_notes),
                "line_count": l_count,
                "total_count": total_count,
                "preview": preview,
            })
        annotated.sort(key=lambda x: x["order"])
        return annotated

    def _load_or_create_history(self) -> List[Dict[str, Any]]:
        if self.history_path.exists():
            try:
                with open(self.history_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    return data
            except (json.JSONDecodeError, OSError):
                pass
        with open(self.history_path, "w", encoding="utf-8") as f:
            json.dump([], f, ensure_ascii=False, indent=2)
        return []

    def append_history(self, record: Dict[str, Any]) -> None:
        self.history.append(record)
        with open(self.history_path, "w", encoding="utf-8") as f:
            json.dump(self.history, f, ensure_ascii=False, indent=2)

    def update_history_review(self, index: int, review_text: str) -> None:
        if 0 <= index < len(self.history):
            self.history[index].setdefault("reviews", []).append(
                {
                    "reviewed_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "note": review_text,
                }
            )
            with open(self.history_path, "w", encoding="utf-8") as f:
                json.dump(self.history, f, ensure_ascii=False, indent=2)

    def delete_history(self, index: int) -> Optional[Dict[str, Any]]:
        if 0 <= index < len(self.history):
            removed = self.history.pop(index)
            with open(self.history_path, "w", encoding="utf-8") as f:
                json.dump(self.history, f, ensure_ascii=False, indent=2)
            return removed
        return None

    def reset_history(self) -> Optional[Path]:
        backup_file: Optional[Path] = None
        if self.history:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_file = self.backup_dir / f"divination_history_backup_{ts}.json"
            with open(backup_file, "w", encoding="utf-8") as f:
                json.dump(self.history, f, ensure_ascii=False, indent=2)
        self.history = []
        with open(self.history_path, "w", encoding="utf-8") as f:
            json.dump(self.history, f, ensure_ascii=False, indent=2)
        return backup_file

    def get_hexagram(self, binary: str) -> Dict[str, Any]:
        if binary not in self.hexagrams:
            raise KeyError(f"資料庫中找不到二進位編碼 '{binary}' 對應的卦象。")
        return self.hexagrams[binary]

    def search_hexagram(self, keyword: str) -> List[Dict[str, Any]]:
        kw = keyword.strip()
        results: List[Dict[str, Any]] = []
        if kw.isdigit():
            order = int(kw)
            if order in self.hexagrams_by_order:
                return [self.hexagrams_by_order[order]]
        for h in self.hexagrams_by_order.values():
            if kw in h.get("name", "") or kw in h.get("short_name", ""):
                results.append(h)
        return results


# ==============================================================================
# 模組 2：古典視覺與終端機動畫引擎 (VisualEngine)
# ==============================================================================

class VisualEngine:
    """負責古典玄墨鎏金配色、書冊雙線框排版與起卦動畫。"""

    # ANSI 色彩控制碼
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    GOLD = "\033[38;5;220m"      # 鎏金（卦名、標題、經文重點）
    AMBER = "\033[38;5;214m"     # 琥珀金（邊框與輔助標題）
    CRIMSON = "\033[38;5;196m"   # 硃砂紅（動爻標記 ○ ×）
    JADE = "\033[38;5;79m"       # 青玉色（白話與引導語）
    INK_GRAY = "\033[38;5;244m"  # 淡墨灰（次要資訊）
    IVORY = "\033[38;5;255m"     # 宣紙白（內文）

    def __init__(self, config: Dict[str, Any]) -> None:
        self.anim_cfg = config.get("animation", {})
        self.disp_cfg = config.get("display", {})
        self.use_colors = bool(self.disp_cfg.get("use_colors", True))
        self.anim_enabled = bool(self.anim_cfg.get("enabled", True))
        speed = str(self.anim_cfg.get("speed", "normal")).lower()
        self.speed_factor = {"fast": 0.35, "normal": 1.0, "slow": 1.6}.get(speed, 1.0)
        if speed == "off":
            self.anim_enabled = False
        self.box_width = int(self.disp_cfg.get("box_width", 72))
        self._enable_windows_ansi()

    @staticmethod
    def _enable_windows_ansi() -> None:
        if os.name == "nt":
            try:
                import ctypes
                kernel32 = ctypes.windll.kernel32
                handle = kernel32.GetStdHandle(-11)
                mode = ctypes.c_ulong()
                if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                    kernel32.SetConsoleMode(handle, mode.value | 0x0004)
            except Exception:
                pass

    def c(self, text: str, color: str) -> str:
        if not self.use_colors:
            return text
        return f"{color}{text}{self.RESET}"

    def sleep(self, seconds: float) -> None:
        if self.anim_enabled:
            time.sleep(seconds * self.speed_factor)

    @staticmethod
    def clear_screen() -> None:
        if sys.stdout.isatty():
            os.system("cls" if os.name == "nt" else "clear")

    def print_banner(self) -> None:
        w = self.box_width
        top = "╔" + "═" * (w - 2) + "╗"
        bot = "╚" + "═" * (w - 2) + "╝"
        mid = "╟" + "─" * (w - 2) + "╢"
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        bagua_line = "☰乾  ☱兌  ☲離  ☳震   ☯   ☴巽  ☵坎  ☶艮  ☷坤"
        print(self.c(self._center_cjk(bagua_line, w), self.AMBER + self.BOLD))
        print(self.c(top, self.AMBER))
        title = "易 經 占 卜 研 讀 儀"
        print(self.c("║", self.AMBER) + self.c(self._center_cjk(title, w - 2), self.GOLD + self.BOLD) + self.c("║", self.AMBER))
        sub = "「無思也，無為也，寂然不動，感而遂通天下之故。」"
        print(self.c("║", self.AMBER) + self.c(self._center_cjk(sub, w - 2), self.JADE) + self.c("║", self.AMBER))
        print(self.c(mid, self.AMBER))
        time_line = f"當前起念時辰：{now_str}"
        print(self.c("║", self.AMBER) + self.c(self._center_cjk(time_line, w - 2), self.INK_GRAY) + self.c("║", self.AMBER))
        print(self.c(bot, self.AMBER))

    def print_section_header(self, title: str) -> None:
        print()
        print(self.c(f"【 {title} 】", self.GOLD + self.BOLD))
        print(self.c("─" * self.box_width, self.AMBER))

    def print_wrapped(self, label: str, text: str, label_color: Optional[str] = None) -> None:
        lbl_col = label_color or self.JADE
        prefix = f"  {label}：" if label else "  "
        wrapped = textwrap.wrap(text, width=max(30, self.box_width - 8))
        if not wrapped:
            return
        print(self.c(prefix, lbl_col + self.BOLD) + self.c(wrapped[0], self.IVORY))
        indent = " " * self._display_width(prefix)
        for line in wrapped[1:]:
            print(indent + self.c(line, self.IVORY))

    def animate_taiji_intro(self) -> None:
        if not self.anim_enabled or not sys.stdout.isatty():
            print(self.c("\n  ☯ 洗心退藏於密，凝神靜氣起卦...\n", self.JADE))
            return
        trigrams = ["☰ 乾", "☱ 兌", "☲ 離", "☳ 震", "☴ 巽", "☵ 坎", "☶ 艮", "☷ 坤"]
        spins = int(self.anim_cfg.get("taiji_spins", 6))
        print()
        for i in range(spins):
            t = trigrams[i % len(trigrams)]
            sys.stdout.write(
                f"\r  {self.c('☯', self.GOLD)} {self.c('天地定位，太極生兩儀...', self.JADE)} "
                f"{self.c(f'[ {t} ]', self.AMBER)}"
            )
            sys.stdout.flush()
            self.sleep(0.14)
        sys.stdout.write(
            f"\r  {self.c('☯', self.GOLD)} {self.c('心誠則靈，六爻即將依序顯現。', self.JADE)}          \n\n"
        )
        sys.stdout.flush()
        self.sleep(0.25)

    def animate_coin_toss(self, yao_index: int, line_result: Dict[str, Any]) -> None:
        """模擬第 yao_index 爻（1~6）三枚銅錢翻轉與落定動畫。"""
        pos_name = LINE_POS_NAMES[yao_index - 1]
        coins = line_result["coins"]  # e.g. ["正", "反", "正"]
        val = line_result["value"]
        name = line_result["type_name"]
        is_moving = line_result["is_moving"]

        if self.anim_enabled and sys.stdout.isatty():
            flips = int(self.anim_cfg.get("coin_flips", 5))
            frames = ["(◎  ◎  ◎)", "(○  ◎  ●)", "(●  ○  ◎)", "(◎  ●  ○)"]
            for f in range(flips):
                fr = frames[f % len(frames)]
                sys.stdout.write(
                    f"\r  正在擲第 {yao_index} 次（{pos_name}）：{self.c(fr, self.GOLD)} 銅錢翻轉中..."
                )
                sys.stdout.flush()
                self.sleep(0.10)

        coin_str = " ".join(
            self.c("字(陽)", self.GOLD) if c == "正" else self.c("背(陰)", self.INK_GRAY)
            for c in coins
        )
        glyph = self._format_yao_glyph(val, is_moving)
        tag = self.c(f"[{name} · 動爻]", self.CRIMSON + self.BOLD) if is_moving else self.c(f"[{name}]", self.JADE)
        sys.stdout.write(
            f"\r  第 {yao_index} 次（{pos_name}）：{coin_str}  ➔  {glyph}  {tag}          \n"
        )
        sys.stdout.flush()
        self.sleep(0.22)

    def animate_hexagram_build(self, lines: List[Dict[str, Any]]) -> None:
        """動畫顯示六爻由初爻至上爻逐層升起（最後排版為上爻在頂、初爻在底）。"""
        if not self.anim_enabled or not sys.stdout.isatty():
            return
        print(self.c("\n  ── 六爻由下往上排盤顯象 ──", self.AMBER))
        for step in range(1, 7):
            part = lines[:step]
            summary = "  ".join(
                f"{LINE_POS_NAMES[i]}{'━━━' if part[i]['bit'] == '1' else '━ ━'}"
                for i in range(step)
            )
            sys.stdout.write(f"\r  {self.c(summary, self.GOLD)}")
            sys.stdout.flush()
            self.sleep(0.16)
        print("\n")

    def _format_yao_glyph(self, val: int, is_moving: bool) -> str:
        if val in (7, 9):
            base = self.c("━━━━━━━", self.GOLD)
            mark = self.c(" ○", self.CRIMSON + self.BOLD) if is_moving else "  "
            return base + mark
        base = self.c("━━━ ━━━", self.IVORY)
        mark = self.c(" ×", self.CRIMSON + self.BOLD) if is_moving else "  "
        return base + mark

    def render_hexagram_comparison(
        self,
        ben_hex: Dict[str, Any],
        bian_hex: Optional[Dict[str, Any]],
        hu_hex: Optional[Dict[str, Any]],
        lines: List[Dict[str, Any]],
    ) -> None:
        """並排繪製 本卦（現況） vs 變卦（趨勢）及 互卦（內在脈絡）。"""
        has_moving = bian_hex is not None and ben_hex["binary"] != bian_hex["binary"]
        print()
        if has_moving:
            header = (
                f"  {self.c('【本卦｜現況】', self.GOLD + self.BOLD)}"
                f"{ben_hex['symbol']} {self.c(ben_hex['name'], self.GOLD)} "
                f"({ben_hex['upper_trigram']}上{ben_hex['lower_trigram']}下)"
                f"    ➔    "
                f"{self.c('【之卦／變卦｜趨勢】', self.JADE + self.BOLD)}"
                f"{bian_hex['symbol']} {self.c(bian_hex['name'], self.JADE)} "
                f"({bian_hex['upper_trigram']}上{bian_hex['lower_trigram']}下)"
            )
        else:
            header = (
                f"  {self.c('【本卦｜六爻皆靜】', self.GOLD + self.BOLD)}"
                f"{ben_hex['symbol']} {self.c(ben_hex['name'], self.GOLD)} "
                f"({ben_hex['upper_trigram']}上{ben_hex['lower_trigram']}下)"
            )
        print(header)
        if hu_hex and self.disp_cfg.get("show_hu_gua", True):
            print(
                self.c(
                    f"  【互卦｜內在隱藏脈絡】：{hu_hex['symbol']} {hu_hex['name']} "
                    f"({hu_hex['upper_trigram']}上{hu_hex['lower_trigram']}下)",
                    self.INK_GRAY,
                )
            )

        print(self.c("  " + "─" * (self.box_width - 4), self.AMBER))
        # 由上爻（index 5）往下印到初爻（index 0）
        for idx in range(5, -1, -1):
            ln = lines[idx]
            pos_label = LINE_POS_NAMES[idx]
            ben_glyph = self._format_yao_glyph(ln["value"], ln["is_moving"])
            ben_yao_name = ben_hex["lines"][idx]["name"]
            trigram_tag = "外卦" if idx == 4 else ("內卦" if idx == 1 else "    ")

            if has_moving and bian_hex is not None:
                bian_bit = bian_hex["binary"][idx]
                bian_val = 7 if bian_bit == "1" else 8
                bian_glyph = self._format_yao_glyph(bian_val, False)
                bian_yao_name = bian_hex["lines"][idx]["name"]
                arrow = self.c(" ➔ ", self.CRIMSON) if ln["is_moving"] else "   "
                print(
                    f"  {self.c(trigram_tag, self.INK_GRAY)} {pos_label}({ben_yao_name}) "
                    f"{ben_glyph}{arrow}{bian_glyph} ({bian_yao_name})"
                )
            else:
                print(
                    f"  {self.c(trigram_tag, self.INK_GRAY)} {pos_label}({ben_yao_name}) {ben_glyph}"
                )
        print(self.c("  " + "─" * (self.box_width - 4), self.AMBER))

    @staticmethod
    def _display_width(s: str) -> int:
        width = 0
        for ch in s:
            width += 2 if ord(ch) > 127 else 1
        return width

    def _center_cjk(self, s: str, total_width: int) -> str:
        w = self._display_width(s)
        if w >= total_width:
            return s
        left = (total_width - w) // 2
        right = total_width - w - left
        return " " * left + s + " " * right


# ==============================================================================
# 模組 3：真隨機起卦與排盤演算法 (DivinationEngine)
# ==============================================================================

class DivinationEngine:
    """負責三種起卦模式、真隨機熵池混合、排盤、變卦、互卦與斷卦規則計算。"""

    def __init__(self, human_timing_mix: bool = True) -> None:
        self.human_timing_mix = human_timing_mix

    def true_random_coin_toss(self, press_ns: Optional[int] = None) -> Dict[str, Any]:
        """
        模擬擲三枚銅錢（使用 OS 硬體熵池 secrets + 奈秒級按鍵時間微差 SHA-256 雜湊）。
        機率嚴格符合傳統三枚銅錢：
          - 3字(正面, 3+3+3=9) -> 老陽 (1/8)
          - 2字1背(3+3+2=8)    -> 少陰 (3/8)
          - 1字2背(3+2+2=7)    -> 少陽 (3/8)
          - 3背(反面, 2+2+2=6) -> 老陰 (1/8)
        """
        hw_entropy = secrets.token_bytes(32)
        if self.human_timing_mix:
            ns = press_ns if press_ns is not None else time.perf_counter_ns()
            mix_input = hw_entropy + ns.to_bytes(16, "big", signed=False)
        else:
            mix_input = hw_entropy

        digest = hashlib.sha256(mix_input).digest()
        coins: List[str] = []
        # 取雜湊的前 3 個位元組的最低位元，確保 3 枚銅錢彼此獨立且均勻 50/50
        for i in range(3):
            is_front = (digest[i] & 1) == 1
            coins.append("正" if is_front else "反")
        return self.interpret_coins(coins)

    @staticmethod
    def interpret_coins(coins: List[str]) -> Dict[str, Any]:
        """將三枚銅錢的正反面結果轉換為 6/7/8/9 與陰陽動靜資訊。"""
        front_count = sum(1 for c in coins if c == "正")
        # 正(字)=3, 反(背)=2
        total_val = front_count * 3 + (3 - front_count) * 2
        return DivinationEngine.line_from_value(total_val, coins=coins)

    @staticmethod
    def line_from_value(value: int, coins: Optional[List[str]] = None) -> Dict[str, Any]:
        if value == 9:
            return {
                "value": 9, "bit": "1", "changed_bit": "0",
                "is_moving": True, "type_name": "老陽",
                "coins": coins or ["正", "正", "正"],
            }
        if value == 7:
            return {
                "value": 7, "bit": "1", "changed_bit": "1",
                "is_moving": False, "type_name": "少陽",
                "coins": coins or ["正", "反", "反"],
            }
        if value == 8:
            return {
                "value": 8, "bit": "0", "changed_bit": "0",
                "is_moving": False, "type_name": "少陰",
                "coins": coins or ["正", "正", "反"],
            }
        if value == 6:
            return {
                "value": 6, "bit": "0", "changed_bit": "1",
                "is_moving": True, "type_name": "老陰",
                "coins": coins or ["反", "反", "反"],
            }
        raise ValueError(f"無效的爻值：{value}（必須為 6, 7, 8, 9）")

    @staticmethod
    def parse_manual_input(raw: str) -> Dict[str, Any]:
        """
        解析使用者手動輸入的實測結果：
        支援 '6', '7', '8', '9' 或三字組合如 '正正反', '字背背', '110', '000'。
        """
        s = raw.strip().replace(" ", "").replace(",", "")
        if s in ("6", "7", "8", "9"):
            return DivinationEngine.line_from_value(int(s))

        if len(s) == 3:
            coins: List[str] = []
            for ch in s:
                if ch in ("正", "字", "陽", "1", "H", "h"):
                    coins.append("正")
                elif ch in ("反", "背", "陰", "0", "T", "t"):
                    coins.append("反")
                else:
                    raise ValueError(f"無法辨識的字元 '{ch}'")
            return DivinationEngine.interpret_coins(coins)

        raise ValueError("格式不符，請輸入 6/7/8/9 或三枚銅錢組合（例如：正正反、110）。")

    @staticmethod
    def meihua_from_numbers(num1: int, num2: int, num3: int) -> Tuple[List[Dict[str, Any]], str]:
        """
        梅花易數起卦：
          - 第一組數字 % 8 (整除取8) ➔ 下卦（內卦，初～三爻）
          - 第二組數字 % 8 (整除取8) ➔ 上卦（外卦，四～上爻）
          - 第三組數字 % 6 (整除取6) ➔ 動爻位置（1～6）
        """
        lower_idx = (num1 % 8) or 8
        upper_idx = (num2 % 8) or 8
        moving_pos = (num3 % 6) or 6

        lower_trigram = TRIGRAM_BY_NUM[lower_idx]
        upper_trigram = TRIGRAM_BY_NUM[upper_idx]
        full_binary = lower_trigram["binary"] + upper_trigram["binary"]

        lines: List[Dict[str, Any]] = []
        for idx, bit in enumerate(full_binary, start=1):
            is_moving = (idx == moving_pos)
            if bit == "1":
                val = 9 if is_moving else 7
            else:
                val = 6 if is_moving else 8
            lines.append(DivinationEngine.line_from_value(val))

        formula_note = (
            f"下卦：{num1} % 8 = {lower_idx}（{lower_trigram['symbol']}{lower_trigram['name']}）｜"
            f"上卦：{num2} % 8 = {upper_idx}（{upper_trigram['symbol']}{upper_trigram['name']}）｜"
            f"動爻：{num3} % 6 = {moving_pos}（{LINE_POS_NAMES[moving_pos - 1]}）"
        )
        return lines, formula_note

    @staticmethod
    def meihua_from_datetime(dt: Optional[datetime] = None) -> Tuple[List[Dict[str, Any]], str]:
        """以當下時間起卦（月+日 求下卦，月+日+時辰數 求上卦，總和求動爻）。"""
        now = dt or datetime.now()
        # 時辰換算：23:00-01:00 為子時(1), 01:00-03:00 為丑時(2)...
        hour_idx = ((now.hour + 1) // 2) % 12 + 1
        branch_name = EARTHLY_BRANCHES[hour_idx - 1][0]
        num1 = now.month + now.day
        num2 = now.month + now.day + hour_idx
        num3 = num2
        lines, note = DivinationEngine.meihua_from_numbers(num1, num2, num3)
        return lines, f"時間起卦（{now.month}月{now.day}日 {branch_name}）➔ {note}"

    @staticmethod
    def compute_hexagrams(lines: List[Dict[str, Any]]) -> Dict[str, Any]:
        """由六爻（index 0=初爻 .. index 5=上爻）計算本卦、變卦、互卦與動爻清單。"""
        if len(lines) != 6:
            raise ValueError("六爻長度必須為 6。")

        ben_binary = "".join(ln["bit"] for ln in lines)
        bian_binary = "".join(ln["changed_bit"] for ln in lines)
        moving_positions = [idx + 1 for idx, ln in enumerate(lines) if ln["is_moving"]]

        # 互卦：下互取 2,3,4 爻 (index 1,2,3)，上互取 3,4,5 爻 (index 2,3,4)
        hu_binary = ben_binary[1:4] + ben_binary[2:5]

        return {
            "ben_binary": ben_binary,
            "bian_binary": bian_binary,
            "hu_binary": hu_binary,
            "moving_positions": moving_positions,
            "has_change": len(moving_positions) > 0,
        }

    @staticmethod
    def get_interpretation_focus(
        ben_hex: Dict[str, Any],
        bian_hex: Optional[Dict[str, Any]],
        moving_positions: List[int],
    ) -> Dict[str, Any]:
        """
        套用《易學啟蒙》傳統變占優先順序：
          - 0 動爻：看本卦卦辭與大象傳
          - 1 動爻：以本卦該動爻爻辭為主
          - 2 動爻：以本卦兩動爻爻辭為主（偏重上位動爻），兼看變卦
          - 3 動爻：同時參照本卦卦辭與變卦卦辭（本卦為主、變卦為輔）
          - 4 動爻：以變卦兩靜爻爻辭為主（偏重下位靜爻）
          - 5 動爻：以變卦唯一靜爻爻辭為主
          - 6 動爻：乾坤看「用九／用六」；其餘看變卦卦辭與大象傳
        """
        count = len(moving_positions)
        if count == 0:
            return {
                "rule_title": "六爻皆靜（無動爻）",
                "guidance": "局勢相對穩定，請以【本卦卦辭】與【大象傳】作為核心指引。",
                "focus_type": "ben_gua_ci",
                "focus_lines": [],
            }
        if count == 1:
            pos = moving_positions[0]
            return {
                "rule_title": f"單一動爻（{LINE_POS_NAMES[pos - 1]}發動）",
                "guidance": f"變化集中在單一關鍵點，請優先研讀本卦【{ben_hex['lines'][pos - 1]['name']}】爻辭與小象傳，並參照變卦趨勢。",
                "focus_type": "ben_lines",
                "focus_lines": [pos],
            }
        if count == 2:
            p1, p2 = moving_positions
            return {
                "rule_title": f"兩爻皆動（{LINE_POS_NAMES[p1 - 1]}、{LINE_POS_NAMES[p2 - 1]}）",
                "guidance": f"請以本卦這兩爻的爻辭為主（傳統偏重較上方的【{ben_hex['lines'][p2 - 1]['name']}】），同時對照變卦卦辭。",
                "focus_type": "ben_lines",
                "focus_lines": [p1, p2],
            }
        if count == 3:
            return {
                "rule_title": "三爻發動（正處轉折半途）",
                "guidance": "變動幅度較大，請同時對照【本卦卦辭】（現況基礎）與【變卦卦辭】（未來走向），以本卦為主、變卦為輔。",
                "focus_type": "both_gua_ci",
                "focus_lines": moving_positions,
            }
        if count == 4:
            static_pos = [p for p in range(1, 7) if p not in moving_positions]
            return {
                "rule_title": "四爻發動（大勢已轉向變卦）",
                "guidance": f"多數爻位皆變，局勢已偏向變卦，請參照變卦的兩個靜爻（以較下方的【{bian_hex['lines'][static_pos[0] - 1]['name']}】為主）以及變卦卦辭。",
                "focus_type": "bian_lines",
                "focus_lines": static_pos,
            }
        if count == 5:
            static_pos = [p for p in range(1, 7) if p not in moving_positions]
            return {
                "rule_title": "五爻發動（幾近全面轉換）",
                "guidance": f"局勢即將全面轉入變卦，請重點研讀變卦中唯一未動的【{bian_hex['lines'][static_pos[0] - 1]['name']}】爻辭。",
                "focus_type": "bian_lines",
                "focus_lines": static_pos,
            }
        # count == 6
        if ben_hex["binary"] in ("111111", "000000") and ben_hex.get("yong_line"):
            yong_name = ben_hex["yong_line"]["name"]
            return {
                "rule_title": f"六爻全動（啟用專屬「{yong_name}」）",
                "guidance": f"極為罕見的六爻全動！請以本卦專屬的【{yong_name}】經文作為最高指引，並對照變卦。",
                "focus_type": "yong_line",
                "focus_lines": [],
            }
        return {
            "rule_title": "六爻全動（乾坤以外）",
            "guidance": "物極必反、格局完全翻轉，請直接以【變卦卦辭】與【變卦大象傳】作為核心指引。",
            "focus_type": "bian_gua_ci",
            "focus_lines": [],
        }


# ==============================================================================
# 模組 4：互動式應用與解卦流程 (OracleApp)
# ==============================================================================

class OracleApp:
    """整合主選單、卜卦流程、個人心得讀寫與歷史覆盤功能。"""

    def __init__(self, base_dir: Optional[Path] = None) -> None:
        self.dm = DataManager(base_dir)
        self.ve = VisualEngine(self.dm.config)
        mix = bool(self.dm.config.get("entropy", {}).get("human_timing_mix", True))
        self.engine = DivinationEngine(human_timing_mix=mix)

    def run(self) -> None:
        self.ve.clear_screen()
        self.ve.print_banner()
        while True:
            print()
            print(self.ve.c("  ═══════════════════ 主 選 單 ═══════════════════", self.ve.AMBER))
            print(self.ve.c("  [1]", self.ve.GOLD) + " 淨心起卦（靈動金錢卦 ／ 實體手動輸入 ／ 梅花易數）")
            print(self.ve.c("  [2]", self.ve.GOLD) + " 研讀六十四卦與新增「個人心得註解」")
            print(self.ve.c("  [3]", self.ve.GOLD) + " 占卜歷史日誌與「事後覆盤筆記」")
            print(self.ve.c("  [4]", self.ve.GOLD) + " 系統狀態與資料庫檢查（檢視設定與資料筆數）")
            print(self.ve.c("  [5]", self.ve.GOLD) + " 觀象斷卦指引（本互變卦、動爻斷法與梅花體用）")
            print(self.ve.c("  [0]", self.ve.INK_GRAY) + " 退藏於密（離開程式）")
            choice = input(self.ve.c("\n  請選擇功能編號：", self.ve.JADE)).strip()

            if choice == "1":
                self.flow_divination()
            elif choice == "2":
                self.flow_study_and_notes()
            elif choice == "3":
                self.flow_history_review()
            elif choice == "4":
                self.flow_system_status()
            elif choice == "5":
                self.flow_interpretation_guide()
            elif choice == "0":
                print(self.ve.c("\n  願易道清朗，助君決疑。後會有期。\n", self.ve.JADE))
                break
            else:
                print(self.ve.c("  輸入無效，請重新選擇。", self.ve.CRIMSON))

    # ------------------------------------------------------------------
    # 流程 1：淨心起卦
    # ------------------------------------------------------------------
    def flow_divination(self) -> None:
        self.ve.print_section_header("第一步：選定問事類別與問題")
        categories = self.dm.config.get("categories", DEFAULT_CONFIG["categories"])
        for idx, cat in enumerate(categories, start=1):
            print(f"  [{idx}] {cat}")

        cat_choice = input(self.ve.c("\n  請輸入類別編號（預設 1）：", self.ve.JADE)).strip() or "1"
        if cat_choice.isdigit() and 1 <= int(cat_choice) <= len(categories):
            category = categories[int(cat_choice) - 1]
        else:
            category = categories[0]

        if category == "其他自訂":
            custom = input(self.ve.c("  請輸入自訂類別名稱：", self.ve.JADE)).strip()
            if custom:
                category = custom

        question = input(self.ve.c("  請輸入您想占問的具體事項（可簡述）：", self.ve.JADE)).strip()
        if not question:
            question = "（未填寫具體問題，單純觀象）"

        self.ve.print_section_header("第二步：選擇起卦方式")
        print(self.ve.c("  [1]", self.ve.GOLD) + " 靈動金錢卦（電腦真隨機：OS 硬體熵池 ＋ 按鍵奈秒微差）")
        print(self.ve.c("  [2]", self.ve.GOLD) + " 實體銅錢輸入（輸入手邊實測的 6 次擲幣結果）")
        print(self.ve.c("  [3]", self.ve.GOLD) + " 梅花易數（輸入三組直覺數字，或以當下時辰起卦）")
        method = input(self.ve.c("\n  請選擇起卦方式（預設 1）：", self.ve.JADE)).strip() or "1"

        lines: List[Dict[str, Any]] = []
        method_label = ""
        extra_note = ""

        if method == "1":
            method_label = "靈動金錢卦（電腦真隨機）"
            self.ve.animate_taiji_intro()
            print(self.ve.c("  提示：每次按下 [Enter] 時，系統會融合當下奈秒時間與硬體隨機數擲出一爻。\n", self.ve.INK_GRAY))
            for i in range(1, 7):
                input(self.ve.c(f"  ▶ 請凝神並按 [Enter] 擲出第 {i} 次（{LINE_POS_NAMES[i - 1]}）...", self.ve.AMBER))
                press_ns = time.perf_counter_ns()
                res = self.engine.true_random_coin_toss(press_ns=press_ns)
                lines.append(res)
                self.ve.animate_coin_toss(i, res)

        elif method == "2":
            method_label = "實體銅錢手動輸入"
            print(self.ve.c("\n  請依「由初爻至上爻」順序輸入 6 次實測結果。", self.ve.JADE))
            print(self.ve.c("  支援格式：6(老陰) / 7(少陽) / 8(少陰) / 9(老陽)，或三枚銅錢組合如「正正反」、「110」。\n", self.ve.INK_GRAY))
            for i in range(1, 7):
                while True:
                    raw = input(self.ve.c(f"  請輸入第 {i} 次（{LINE_POS_NAMES[i - 1]}）結果：", self.ve.AMBER))
                    try:
                        res = self.engine.parse_manual_input(raw)
                        lines.append(res)
                        print(f"    ➔ 已記錄：{res['type_name']}（{'動爻' if res['is_moving'] else '靜爻'}）")
                        break
                    except ValueError as e:
                        print(self.ve.c(f"    ⚠ {e}", self.ve.CRIMSON))

        elif method == "3":
            method_label = "梅花易數"
            print("\n  [A] 輸入三組直覺數字（1～999）")
            print("  [B] 直接以當下時間（月、日、時辰）起卦")
            sub = (input(self.ve.c("  請選擇 [A/B]（預設 A）：", self.ve.JADE)).strip() or "A").upper()
            if sub == "B":
                lines, extra_note = self.engine.meihua_from_datetime()
            else:
                def ask_int(prompt: str) -> int:
                    while True:
                        val = input(self.ve.c(prompt, self.ve.AMBER)).strip()
                        if val.isdigit() and int(val) > 0:
                            return int(val)
                        print(self.ve.c("    ⚠ 請輸入正整數。", self.ve.CRIMSON))
                n1 = ask_int("  第 1 組數字（決定下卦）：")
                n2 = ask_int("  第 2 組數字（決定上卦）：")
                n3 = ask_int("  第 3 組數字（決定動爻）：")
                lines, extra_note = self.engine.meihua_from_numbers(n1, n2, n3)
            self.ve.animate_taiji_intro()
            print(self.ve.c(f"  {extra_note}", self.ve.JADE))
        else:
            print(self.ve.c("  無效選擇，已返回主選單。", self.ve.CRIMSON))
            return

        # 排盤與動畫顯示
        self.ve.animate_hexagram_build(lines)
        calc = self.engine.compute_hexagrams(lines)
        ben_hex = self.dm.get_hexagram(calc["ben_binary"])
        bian_hex = self.dm.get_hexagram(calc["bian_binary"]) if calc["has_change"] else None
        hu_hex = self.dm.get_hexagram(calc["hu_binary"])

        self.ve.render_hexagram_comparison(ben_hex, bian_hex, hu_hex, lines)
        self._display_full_reading(ben_hex, bian_hex, hu_hex, calc["moving_positions"], category)

        # 自動存檔至歷史日誌
        record = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "category": category,
            "question": question,
            "method": method_label,
            "extra_note": extra_note,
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
        self.dm.append_history(record)
        print(self.ve.c(f"\n  ✔ 本次占卜結果已自動存檔至 {self.dm.history_path.name}。", self.ve.JADE))

        # 詢問是否當下補充心得
        add_note = input(self.ve.c("  是否要針對此卦立即寫入「個人研讀心得」？(y/N)：", self.ve.INK_GRAY)).strip().lower()
        if add_note == "y":
            note = input(self.ve.c("  請輸入心得內容：", self.ve.JADE)).strip()
            if note:
                self.dm.add_or_update_personal_note(ben_hex["binary"], ben_hex["name"], note)
                print(self.ve.c("  ✔ 個人心得已儲存至 iching_personal.json。", self.ve.JADE))

    def _display_full_reading(
        self,
        ben_hex: Dict[str, Any],
        bian_hex: Optional[Dict[str, Any]],
        hu_hex: Dict[str, Any],
        moving_positions: List[int],
        category: Optional[str] = None,
    ) -> None:
        focus = self.engine.get_interpretation_focus(ben_hex, bian_hex, moving_positions)

        self.ve.print_section_header(f"斷卦焦點：{focus['rule_title']}")
        self.ve.print_wrapped("斷卦指引", focus["guidance"], self.ve.GOLD)

        # 依焦點置頂高亮呈現最關鍵的經文
        ftype = focus["focus_type"]
        if ftype in ("ben_gua_ci", "both_gua_ci"):
            self.ve.print_wrapped(f"本卦【{ben_hex['name']}】卦辭", ben_hex["gua_ci"], self.ve.GOLD)
            if ftype == "both_gua_ci" and bian_hex:
                self.ve.print_wrapped(f"變卦【{bian_hex['name']}】卦辭", bian_hex["gua_ci"], self.ve.JADE)
        elif ftype == "ben_lines":
            for pos in focus["focus_lines"]:
                ln_data = ben_hex["lines"][pos - 1]
                self.ve.print_wrapped(f"本卦 {ln_data['name']} 原文", ln_data["text"], self.ve.CRIMSON)
                self.ve.print_wrapped("小象傳", ln_data["xiao_xiang"], self.ve.AMBER)
                self.ve.print_wrapped("白話解析", ln_data["vernacular"], self.ve.JADE)
        elif ftype == "bian_lines" and bian_hex:
            for pos in focus["focus_lines"]:
                ln_data = bian_hex["lines"][pos - 1]
                self.ve.print_wrapped(f"變卦 {ln_data['name']} 原文", ln_data["text"], self.ve.CRIMSON)
                self.ve.print_wrapped("小象傳", ln_data["xiao_xiang"], self.ve.AMBER)
                self.ve.print_wrapped("白話解析", ln_data["vernacular"], self.ve.JADE)
        elif ftype == "yong_line" and ben_hex.get("yong_line"):
            yl = ben_hex["yong_line"]
            self.ve.print_wrapped(yl["name"], yl["text"], self.ve.CRIMSON)
            self.ve.print_wrapped("小象傳", yl["xiao_xiang"], self.ve.AMBER)
            self.ve.print_wrapped("白話解析", yl["vernacular"], self.ve.JADE)
        elif ftype == "bian_gua_ci" and bian_hex:
            self.ve.print_wrapped(f"變卦【{bian_hex['name']}】卦辭", bian_hex["gua_ci"], self.ve.GOLD)
            self.ve.print_wrapped(f"變卦大象傳", bian_hex["da_xiang"], self.ve.AMBER)

        # 完整本卦經傳與白話總論
        self.ve.print_section_header(f"本卦詳解：第 {ben_hex['order']} 卦 {ben_hex['name']} {ben_hex['symbol']}")
        self.ve.print_wrapped("卦辭原文", ben_hex["gua_ci"], self.ve.GOLD)
        if self.dm.config["display"].get("show_tuan_zhuan", True):
            self.ve.print_wrapped("彖傳", ben_hex["tuan_zhuan"], self.ve.AMBER)
        if self.dm.config["display"].get("show_da_xiang", True):
            self.ve.print_wrapped("大象傳", ben_hex["da_xiang"], self.ve.AMBER)
        self.ve.print_wrapped("整體白話", ben_hex["summary_vernacular"], self.ve.JADE)

        # 問事分類專屬建議
        cats = ben_hex.get("categories", {})
        if category and category in cats:
            self.ve.print_section_header(f"問事類別建議：【{category}】")
            self.ve.print_wrapped("本卦指引", cats[category], self.ve.GOLD)
            if bian_hex and category in bian_hex.get("categories", {}):
                self.ve.print_wrapped(f"變卦（{bian_hex['name']}）趨勢", bian_hex["categories"][category], self.ve.JADE)
        else:
            self.ve.print_section_header("各類事項指引總覽")
            for k, v in cats.items():
                self.ve.print_wrapped(k, v, self.ve.JADE)

        # 顯示變卦摘要（若有變卦）
        if bian_hex:
            self.ve.print_section_header(f"之卦／變卦參考：第 {bian_hex['order']} 卦 {bian_hex['name']} {bian_hex['symbol']}")
            self.ve.print_wrapped("變卦卦辭", bian_hex["gua_ci"], self.ve.GOLD)
            self.ve.print_wrapped("變卦大象", bian_hex["da_xiang"], self.ve.AMBER)
            self.ve.print_wrapped("變卦總論", bian_hex["summary_vernacular"], self.ve.JADE)

        # 顯示個人心得註解（若有）
        p_note = self.dm.get_personal_note(ben_hex["binary"])
        if p_note and (p_note.get("general_notes") or p_note.get("line_notes")):
            self.ve.print_section_header("您的個人研讀心得")
            for gn in p_note.get("general_notes", []):
                ts = f"{gn['created_at']}・修:{gn['updated_at']}" if gn.get("updated_at") else gn["created_at"]
                self.ve.print_wrapped(f"全卦筆記 ({ts})", gn["content"], self.ve.GOLD)
            for lpos, lnotes in sorted(p_note.get("line_notes", {}).items(), key=lambda x: int(x[0]) if str(x[0]).isdigit() else 99):
                for ln in lnotes:
                    ts = f"{ln['created_at']}・修:{ln['updated_at']}" if ln.get("updated_at") else ln["created_at"]
                    self.ve.print_wrapped(f"第{lpos}爻筆記 ({ts})", ln["content"], self.ve.JADE)

    # ------------------------------------------------------------------
    # 流程 2：研讀六十四卦與新增個人心得
    # ------------------------------------------------------------------
    def flow_study_and_notes(self) -> None:
        while True:
            self.ve.print_section_header("研讀六十四卦與個人心得管理")
            annotated = self.dm.list_annotated_hexagrams()
            print(self.ve.c("  [1]", self.ve.GOLD) + " 請輸入卦序（1~64）或卦名關鍵字（例如：乾、豫、水雷屯）")
            print(self.ve.c("  [2]", self.ve.GOLD) + f" 已有個人心得註解清單（目前共 {len(annotated)} 卦有筆記）")
            print(self.ve.c("  [0]", self.ve.INK_GRAY) + " 返回上一層（或直接按 Enter）")
            mode = input(self.ve.c("\n  請選擇方式：", self.ve.JADE)).strip()

            if mode == "" or mode == "0":
                return

            target: Optional[Dict[str, Any]] = None
            if mode == "1":
                kw = input(self.ve.c("  請輸入卦序（1~64）或卦名關鍵字：", self.ve.JADE)).strip()
                if not kw:
                    continue
                matches = self.dm.search_hexagram(kw)
                if not matches:
                    print(self.ve.c("  找不到相符的卦象。", self.ve.CRIMSON))
                    continue
                if len(matches) > 1:
                    print("\n  找到多個相符卦象：")
                    for idx, m in enumerate(matches, start=1):
                        print(f"  [{idx}] 第 {m['order']} 卦 {m['name']} {m['symbol']}")
                    sel = input(self.ve.c("  請選擇編號：", self.ve.JADE)).strip()
                    if not sel.isdigit() or not (1 <= int(sel) <= len(matches)):
                        continue
                    target = matches[int(sel) - 1]
                else:
                    target = matches[0]
            elif mode == "2":
                if not annotated:
                    print(self.ve.c("\n  目前尚未建立任何卦象的個人心得註解。", self.ve.INK_GRAY))
                    continue
                print(self.ve.c(f"\n  ── 已有個人心得註解之卦象（共 {len(annotated)} 卦）──", self.ve.AMBER))
                for idx, item in enumerate(annotated, start=1):
                    order_str = f"#{item['order']:02d}" if isinstance(item["order"], int) and item["order"] < 999 else "#?"
                    print(
                        f"  [{idx}] {order_str} {item['name']} {item['symbol']} | "
                        f"共 {item['total_count']} 則（全卦 {item['general_count']}・爻位 {item['line_count']}）"
                    )
                    if item["preview"]:
                        print(self.ve.c(f"      摘要：{item['preview']}", self.ve.INK_GRAY))
                sel = input(self.ve.c(f"\n  請輸入編號直接開啟該卦（1~{len(annotated)}，按 Enter 返回）：", self.ve.JADE)).strip()
                if not sel.isdigit() or not (1 <= int(sel) <= len(annotated)):
                    continue
                target = self.dm.get_hexagram(annotated[int(sel) - 1]["binary"])
            else:
                print(self.ve.c("  輸入無效，請重新選擇。", self.ve.CRIMSON))
                continue

            self._inspect_and_manage_hexagram(target)

    def _inspect_and_manage_hexagram(self, target: Dict[str, Any]) -> None:

        # 顯示完整六爻與原文
        static_lines = [self.engine.line_from_value(7 if b == "1" else 8) for b in target["binary"]]
        hu_hex = self.dm.get_hexagram(target["binary"][1:4] + target["binary"][2:5])
        self.ve.render_hexagram_comparison(target, None, hu_hex, static_lines)
        self._display_full_reading(target, None, hu_hex, [], category=None)

        self.ve.print_section_header("全卦六爻明細")
        for ln in target["lines"]:
            self.ve.print_wrapped(f"{ln['name']} 原文", ln["text"], self.ve.GOLD)
            self.ve.print_wrapped("  白話", ln["vernacular"], self.ve.JADE)

        # 個人研讀心得管理選單（新增／修改／刪除）
        while True:
            notes_flat = self.dm.list_personal_notes_flat(target["binary"])
            self.ve.print_section_header(f"【{target['name']}】個人心得管理（目前共 {len(notes_flat)} 則）")
            if notes_flat:
                for i, item in enumerate(notes_flat, start=1):
                    ts = f"{item['created_at']}・修:{item['updated_at']}" if item.get("updated_at") else item["created_at"]
                    print(f"  [{i}] {item['label']} ({ts})")
                    print(self.ve.c(f"      {item['content']}", self.ve.IVORY))
            else:
                print(self.ve.c("  此卦尚無個人研讀心得。", self.ve.INK_GRAY))

            print()
            print(self.ve.c("  [1]", self.ve.GOLD) + " 新增心得（全卦或指定第 1~6 爻）")
            print(self.ve.c("  [2]", self.ve.GOLD) + " 修改既有心得")
            print(self.ve.c("  [3]", self.ve.GOLD) + " 刪除既有心得")
            print(self.ve.c("  [0]", self.ve.INK_GRAY) + " 返回主選單（或直接按 Enter）")
            act = input(self.ve.c("  請選擇操作：", self.ve.JADE)).strip()

            if act == "" or act == "0":
                break
            elif act == "1":
                pos_raw = input(self.ve.c("  針對特定爻位請輸入 1~6，或直接按 [Enter] 寫全卦心得：", self.ve.JADE)).strip()
                line_pos = int(pos_raw) if pos_raw.isdigit() and 1 <= int(pos_raw) <= 6 else None
                content = input(self.ve.c("  請輸入您的心得或註解：", self.ve.JADE)).strip()
                if content:
                    self.dm.add_or_update_personal_note(target["binary"], target["name"], content, line_pos=line_pos)
                    print(self.ve.c("  ✔ 已成功儲存至 iching_personal.json！", self.ve.JADE))
            elif act == "2":
                if not notes_flat:
                    print(self.ve.c("  目前沒有可修改的心得。", self.ve.INK_GRAY))
                    continue
                nsel = input(self.ve.c(f"  請輸入要修改的心得編號 (1~{len(notes_flat)})：", self.ve.JADE)).strip()
                if not nsel.isdigit() or not (1 <= int(nsel) <= len(notes_flat)):
                    print(self.ve.c("  已取消或編號無效。", self.ve.INK_GRAY))
                    continue
                chosen = notes_flat[int(nsel) - 1]
                print(self.ve.c(f"  原內容：{chosen['content']}", self.ve.INK_GRAY))
                new_txt = input(self.ve.c("  請輸入新的心得內容（直接按 Enter 取消修改）：", self.ve.JADE)).strip()
                if new_txt:
                    self.dm.edit_personal_note(
                        target["binary"], chosen["scope"], chosen["line_key"], chosen["idx"], new_txt
                    )
                    print(self.ve.c("  ✔ 已更新該則個人心得！", self.ve.JADE))
            elif act == "3":
                if not notes_flat:
                    print(self.ve.c("  目前沒有可刪除的心得。", self.ve.INK_GRAY))
                    continue
                nsel = input(self.ve.c(f"  請輸入要刪除的心得編號 (1~{len(notes_flat)})：", self.ve.CRIMSON)).strip()
                if not nsel.isdigit() or not (1 <= int(nsel) <= len(notes_flat)):
                    print(self.ve.c("  已取消或編號無效。", self.ve.INK_GRAY))
                    continue
                chosen = notes_flat[int(nsel) - 1]
                print(self.ve.c(f"  即將刪除：{chosen['label']} — {chosen['content']}", self.ve.INK_GRAY))
                confirm = input(self.ve.c("  確定要刪除此則心得嗎？(y/N)：", self.ve.CRIMSON)).strip().lower()
                if confirm == "y":
                    self.dm.delete_personal_note(
                        target["binary"], chosen["scope"], chosen["line_key"], chosen["idx"]
                    )
                    print(self.ve.c("  ✔ 已刪除該則個人心得。", self.ve.JADE))
            else:
                print(self.ve.c("  無效選項，請重新輸入。", self.ve.CRIMSON))

    # ------------------------------------------------------------------
    # 流程 3：占卜歷史日誌與覆盤（含重現卦象、單筆刪除與全部重置）
    # ------------------------------------------------------------------
    def _replay_history_reading(self, rec: Dict[str, Any]) -> None:
        line_values = rec.get("line_values")
        if line_values and len(line_values) == 6:
            lines = [self.engine.line_from_value(v) for v in line_values]
        else:
            ben_bin = rec["ben_gua"]["binary"]
            moving_set = set(rec.get("moving_positions", []))
            lines = []
            for pos, bit in enumerate(ben_bin, start=1):
                if pos in moving_set:
                    val = 9 if bit == "1" else 6
                else:
                    val = 7 if bit == "1" else 8
                lines.append(self.engine.line_from_value(val))

        calc = self.engine.compute_hexagrams(lines)
        ben_hex = self.dm.get_hexagram(calc["ben_binary"])
        bian_hex = self.dm.get_hexagram(calc["bian_binary"]) if calc["has_change"] else None
        hu_hex = self.dm.get_hexagram(calc["hu_binary"])

        self.ve.render_hexagram_comparison(ben_hex, bian_hex, hu_hex, lines)
        self._display_full_reading(
            ben_hex,
            bian_hex,
            hu_hex,
            calc["moving_positions"],
            rec.get("category"),
        )

    def flow_history_review(self) -> None:
        while True:
            self.ve.print_section_header("占卜歷史日誌與覆盤筆記")
            if not self.dm.history:
                print(self.ve.c("  目前尚無任何占卜紀錄。", self.ve.INK_GRAY))
                return

            total = len(self.dm.history)
            start = max(0, total - 15)
            print(self.ve.c(f"  共 {total} 筆紀錄（顯示最近 {total - start} 筆）：\n", self.ve.INK_GRAY))
            for i in range(start, total):
                rec = self.dm.history[i]
                ben_order = rec["ben_gua"].get("order", "?")
                ben_name = rec["ben_gua"]["name"]
                bian = rec.get("bian_gua")
                if bian:
                    bian_order = bian.get("order", "?")
                    bian_str = f" ➔ #{bian_order:02d} {bian['name']}" if isinstance(bian_order, int) else f" ➔ #{bian_order} {bian['name']}"
                else:
                    bian_str = "（靜卦）"
                ben_tag = f"#{ben_order:02d}" if isinstance(ben_order, int) else f"#{ben_order}"
                rev_count = len(rec.get("reviews", []))
                print(f"  [{i + 1}] {rec['timestamp']} | {rec['category']} | {ben_tag} {ben_name}{bian_str} | 覆盤:{rev_count}則")
                print(self.ve.c(f"      問題：{rec['question']}", self.ve.INK_GRAY))

            print()
            print(self.ve.c("  操作提示：", self.ve.AMBER) + "輸入 [編號] 查看詳情與重現卦象 ｜ [D] 刪除單筆 ｜ [RESET] 清空重置 ｜ [Enter] 返回")
            cmd = input(self.ve.c("  請輸入指令或紀錄編號：", self.ve.JADE)).strip()
            if not cmd:
                return

            upper_cmd = cmd.upper()
            if upper_cmd == "D":
                del_raw = input(self.ve.c(f"  請輸入要刪除的紀錄編號（1~{total}）：", self.ve.AMBER)).strip()
                if not del_raw.isdigit() or not (1 <= int(del_raw) <= total):
                    print(self.ve.c("  ⚠ 無效的紀錄編號。", self.ve.CRIMSON))
                    continue
                d_idx = int(del_raw) - 1
                target = self.dm.history[d_idx]
                confirm = input(self.ve.c(f"  確定刪除紀錄 #{d_idx + 1}（{target['timestamp']}｜{target['ben_gua']['name']}）？(y/N)：", self.ve.CRIMSON)).strip().lower()
                if confirm == "y":
                    self.dm.delete_history(d_idx)
                    print(self.ve.c(f"  ✔ 已刪除紀錄 #{d_idx + 1}。", self.ve.JADE))
                else:
                    print(self.ve.c("  已取消刪除。", self.ve.INK_GRAY))
                continue

            if upper_cmd == "RESET":
                confirm = input(self.ve.c("  ⚠ 即將清空所有占卜紀錄（系統會先自動備份至 backup/）。請輸入 RESET 確認：", self.ve.CRIMSON)).strip()
                if confirm == "RESET":
                    bk = self.dm.reset_history()
                    if bk:
                        print(self.ve.c(f"  ✔ 已自動備份至：{bk.name}，並清空所有歷史紀錄。", self.ve.JADE))
                    else:
                        print(self.ve.c("  ✔ 已清空歷史紀錄。", self.ve.JADE))
                    return
                else:
                    print(self.ve.c("  確認字串不符，已取消重置。", self.ve.INK_GRAY))
                continue

            if not cmd.isdigit() or not (1 <= int(cmd) <= total):
                print(self.ve.c("  ⚠ 無效的輸入，請輸入正確編號或指令。", self.ve.CRIMSON))
                continue

            idx = int(cmd) - 1
            rec = self.dm.history[idx]
            ben_order = rec["ben_gua"].get("order", "?")
            ben_tag = f"#{ben_order:02d}" if isinstance(ben_order, int) else f"#{ben_order}"
            bian = rec.get("bian_gua")
            if bian:
                bian_order = bian.get("order", "?")
                bian_tag = f"#{bian_order:02d}" if isinstance(bian_order, int) else f"#{bian_order}"
                bian_display = f"{bian_tag} {bian['name']}"
            else:
                bian_display = "無（靜卦）"

            self.ve.print_section_header(f"紀錄 #{idx + 1} 詳情")
            print(f"  時間：{rec['timestamp']}")
            print(f"  類別：{rec['category']}  ｜  方式：{rec['method']}")
            if rec.get("extra_note"):
                print(f"  備註：{rec['extra_note']}")
            print(f"  問題：{rec['question']}")
            print(f"  本卦：{ben_tag} {rec['ben_gua']['name']}  ｜  變卦：{bian_display}")
            print(f"  動爻：{rec['moving_positions'] if rec['moving_positions'] else '無'}")
            for rv in rec.get("reviews", []):
                self.ve.print_wrapped(f"覆盤 ({rv['reviewed_at']})", rv["note"], self.ve.GOLD)

            print()
            print("  [1] 重現當時完整排盤與詳解（免跳回主選單）")
            print("  [2] 補寫一則「事後應驗／覆盤筆記」")
            print("  [3] 刪除此筆紀錄")
            print("  [0] 返回歷史清單")
            sub = input(self.ve.c("  請選擇操作 [0~3]：", self.ve.JADE)).strip()

            if sub == "1":
                self._replay_history_reading(rec)
                input(self.ve.c("\n  [按 Enter 返回歷史清單]", self.ve.INK_GRAY))
            elif sub == "2":
                note = input(self.ve.c("  請輸入覆盤內容：", self.ve.JADE)).strip()
                if note:
                    self.dm.update_history_review(idx, note)
                    print(self.ve.c("  ✔ 覆盤筆記已更新儲存！", self.ve.JADE))
            elif sub == "3":
                confirm = input(self.ve.c(f"  確定刪除紀錄 #{idx + 1}（{rec['ben_gua']['name']}）？(y/N)：", self.ve.CRIMSON)).strip().lower()
                if confirm == "y":
                    self.dm.delete_history(idx)
                    print(self.ve.c(f"  ✔ 已刪除紀錄 #{idx + 1}。", self.ve.JADE))
                else:
                    print(self.ve.c("  已取消刪除。", self.ve.INK_GRAY))

    # ------------------------------------------------------------------
    # 流程 5：觀象斷卦指引
    # ------------------------------------------------------------------
    def _print_guide_section(self, sec_id: str) -> None:
        if sec_id == "A":
            self.ve.print_section_header("基礎篇（一）：八卦卦象、卦名與象徵（含注音與口訣）")
            self.ve.print_wrapped(
                "八卦取象口訣",
                "乾三連（ㄑㄧㄢˊ），坤六斷（ㄎㄨㄣ）；震仰盂（ㄓㄣˋ），艮覆碗（ㄍㄣˋ）；"
                "離中虛（ㄌㄧˊ），坎中滿（ㄎㄢˇ）；兌上缺（ㄉㄨㄟˋ），巽下斷（ㄒㄩㄣˋ）。",
                self.ve.JADE,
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
                self.ve.print_wrapped(lbl, desc, self.ve.GOLD)
        elif sec_id == "B":
            self.ve.print_section_header("基礎篇（二）：金錢卦三枚正反（少陰、少陽、老陰、老陽）")
            self.ve.print_wrapped(
                "起卦約定與投擲方式",
                "準備三枚相同硬幣，先約定哪一面為「陽」（常見為有字／幣值面）、哪一面為「陰」（圖案面）。"
                "雙手捧幣默念所問之事，由下往上連擲 6 次（第 1 擲為初爻，第 6 擲為上爻）。",
                self.ve.JADE,
            )
            coin_rules = [
                ("少陽（數值 7｜記號 —｜機率 3/8）", "【1 個陽、2 個陰】（古稱「單」）。屬於靜爻，排變卦時維持陽爻不變。", self.ve.GOLD),
                ("少陰（數值 8｜記號 - -｜機率 3/8）", "【2 個陽、1 個陰】（古稱「拆」）。屬於靜爻，排變卦時維持陰爻不變。", self.ve.GOLD),
                ("老陽（數值 9｜記號 — ○｜機率 1/8）", "【3 個都是陽】（古稱「重」）。陽極變陰，屬於動爻，排變卦時會翻轉成陰爻。", self.ve.CRIMSON),
                ("老陰（數值 6｜記號 - - ×｜機率 1/8）", "【3 個都是陰】（古稱「交」）。陰極變陽，屬於動爻，排變卦時會翻轉成陽爻。", self.ve.CRIMSON),
            ]
            for lbl, desc, col in coin_rules:
                self.ve.print_wrapped(lbl, desc, col)
            self.ve.print_wrapped(
                "口訣速記與古法補充",
                "「三枚相同就是老（動爻），兩同一異就是少（靜爻）；少不變、老必變。」"
                "（註：古籍亦有一派以銅錢光面為陽、字面為陰，實務上只要起卦前選定並維持一致即可。）",
                self.ve.JADE,
            )
        elif sec_id == "C":
            self.ve.print_section_header("基礎篇（三）：六爻爻名組合安排（初二三四五上 × 九六）")
            self.ve.print_wrapped(
                "組合規則",
                "六爻由下往上數，位置依序為「初、二、三、四、五、上」；陽爻（—）統一稱「九」，陰爻（- -）統一稱「六」。",
                self.ve.GOLD,
            )
            self.ve.print_wrapped(
                "書寫語序",
                "頭尾順讀（位置在前）：初九、初六、上九、上六；中間倒讀（陰陽在前）：九二、六二、九三、六三、九四、六四、九五、六五。",
                self.ve.JADE,
            )
            self.ve.print_wrapped(
                "為何用九六",
                "在揲蓍與金錢卦所得的四個數（6 老陰、7 少陽、8 少陰、9 老陽）中，七與八是不變的靜爻，只有九與六是會變動的動爻。"
                "《周易》「以變為占」，因此經文統一取「九」代表陽爻、「六」代表陰爻（並非代表該爻一定是本次的動爻）。",
                self.ve.GOLD,
            )
        elif sec_id == "1":
            self.ve.print_section_header("一、本卦、互卦、之卦（變卦）與錯綜卦定位")
            self.ve.print_wrapped("本卦（現況）", "代表問事當下的起始狀態、眼前處境與根本架構，在古占法亦稱為「貞」。", self.ve.GOLD)
            self.ve.print_wrapped("互卦（過程）", "取本卦二三四爻為下卦、三四五爻為上卦，象徵事情發展中段、隱而不顯的內部牽動與潛在變數。", self.ve.AMBER)
            self.ve.print_wrapped("之卦（變卦／趨勢）", "本卦動爻陰陽轉化後形成的新卦，代表事態演變的最終走向、結果或環境轉折，在古占法亦稱為「悔」。", self.ve.JADE)
            self.ve.print_wrapped("錯卦（旁通／盲區）", "六爻陰陽全部反轉，用以檢視事物的對立面、潛在風險或自己未察覺的盲區。", self.ve.INK_GRAY)
            self.ve.print_wrapped("綜卦（覆卦／換位）", "將原卦上下倒置（一百八十度翻轉），代表站在對方或旁觀者的立場換位思考。", self.ve.INK_GRAY)
        elif sec_id == "2":
            self.ve.print_section_header("二、動爻多寡判讀規則（朱熹《易學啟蒙》變占法）")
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
                self.ve.print_wrapped(lbl, desc, self.ve.GOLD)
        elif sec_id == "3":
            self.ve.print_section_header("三、內外卦（貞悔）與六爻位階含義")
            self.ve.print_wrapped("下卦（初～三爻）", "稱為「內卦」或「貞」，多指問事者自身、內部團隊、主觀準備或事情的前半段。", self.ve.JADE)
            self.ve.print_wrapped("上卦（四～上爻）", "稱為「外卦」或「悔」，多指外部環境、對手、合作方或事情的後半段發展。", self.ve.JADE)
            positions = [
                ("初爻（萌芽潛藏）", "事情剛起步，根基尚淺，宜潛修蓄力、審慎觀察，不宜躁進。"),
                ("二爻（中正根基）", "居內卦之中，常代表行事踏實、內部資源穩固，多有良助之象。"),
                ("三爻（過渡險關）", "居內卦之頂、將出未出，處於內外交替的轉折點，易多憂懼或遇阻力。"),
                ("四爻（近君輔佐）", "剛進入外卦，地位雖高卻臨近主位，須格外注意進退分寸與協調合作。"),
                ("五爻（尊位核心）", "居外卦之中，代表決策中心、主導權與最關鍵的資源發力點。"),
                ("上爻（物極必反）", "處全卦最頂端，事情已達高點或尾聲，須防盛極而衰、過猶不及。"),
            ]
            for lbl, desc in positions:
                self.ve.print_wrapped(lbl, desc, self.ve.AMBER)
        elif sec_id == "4":
            self.ve.print_section_header("四、梅花易數「體用生剋」速查表")
            self.ve.print_wrapped("體卦與用卦區分", "在梅花易數中，「沒有動爻」的那一卦為【體卦】（代表自己）；「有動爻」的那一卦為【用卦】（代表所問之事或外部人事）。", self.ve.GOLD)
            relations = [
                ("用生體（大吉）", "外部環境主動滋養自己，主有進益、貴人相助、事半功倍。"),
                ("體用比和（順遂）", "體卦與用卦五行相同，主雙方契合、步調一致，謀事順暢。"),
                ("體剋用（可成）", "自己能夠掌控局面並克服阻礙，主事情可成，但需要主動出力。"),
                ("體生用（耗損）", "自己持續付出心力或資源去支應外事，主有消耗、進展較緩。"),
                ("用剋體（不利）", "外在壓力或對手強過自己，主阻礙較大，宜守成避險、靜待時機。"),
            ]
            for lbl, desc in relations:
                self.ve.print_wrapped(lbl, desc, self.ve.JADE)

    def flow_interpretation_guide(self) -> None:
        while True:
            self.ve.print_section_header("觀象斷卦指引")
            print(self.ve.c("  [A]", self.ve.JADE) + " 基礎篇（一）：八卦卦象、卦名與象徵（含注音與口訣）")
            print(self.ve.c("  [B]", self.ve.JADE) + " 基礎篇（二）：金錢卦三枚正反（少陰、少陽、老陰、老陽）")
            print(self.ve.c("  [C]", self.ve.JADE) + " 基礎篇（三）：六爻爻名組合安排（初二三四五上 × 九六）")
            print(self.ve.c("  [1]", self.ve.GOLD) + " 本卦、互卦、之卦（變卦）與錯綜卦定位")
            print(self.ve.c("  [2]", self.ve.GOLD) + " 動爻多寡判讀規則（朱熹《易學啟蒙》0～6 爻斷法表）")
            print(self.ve.c("  [3]", self.ve.GOLD) + " 內外卦（貞悔）與六爻位階含義（初爻至上爻）")
            print(self.ve.c("  [4]", self.ve.GOLD) + " 梅花易數「體用生剋」速查表")
            print(self.ve.c("  [5]", self.ve.GOLD) + " 一次瀏覽全部指引")
            print(self.ve.c("  [0]", self.ve.INK_GRAY) + " 返回主選單（或直接按 Enter）")
            sub = input(self.ve.c("\n  請選擇查閱章節：", self.ve.JADE)).strip().upper()
            if sub == "" or sub == "0":
                break
            elif sub in ("A", "B", "C", "1", "2", "3", "4"):
                self._print_guide_section(sub)
            elif sub == "5":
                for sid in ("A", "B", "C", "1", "2", "3", "4"):
                    self._print_guide_section(sid)
            else:
                print(self.ve.c("  無效選項，請重新輸入。", self.ve.CRIMSON))

    # ------------------------------------------------------------------
    # 流程 4：系統狀態與資料庫檢查
    # ------------------------------------------------------------------
    def flow_system_status(self) -> None:
        self.ve.print_section_header("系統狀態與資料庫檢查")
        schema_ver = self.dm.iching_raw.get("schema_version", "未知")
        p_count = len(self.dm.personal_notes.get("notes_by_binary", {}))
        print(f"  主程式目錄：{self.dm.base_dir}")
        print(f"  核心資料庫：{self.dm.data_path}（已載入 {len(self.dm.hexagrams)} 卦，Schema v{schema_ver}）")
        print(f"  個人心得庫：{self.dm.personal_path}（已記錄 {p_count} 卦筆記）")
        print(f"  占卜日誌庫：{self.dm.history_path}（共 {len(self.dm.history)} 筆紀錄）")
        print(f"  問事分類數：{len(self.dm.config.get('categories', []))} 類")
        print(f"  動畫特效　：{'開啟' if self.ve.anim_enabled else '關閉'}（速度：{self.dm.config['animation'].get('speed')}）")
        print(f"  真隨機熵池：OS secrets + {'按鍵奈秒微差混合' if self.engine.human_timing_mix else '純硬體熵池'}")


if __name__ == "__main__":
    try:
        app = OracleApp()
        app.run()
    except FileNotFoundError as err:
        print(f"\n[啟動失敗] {err}\n")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n\n  已中斷操作，退藏於密。\n")
        sys.exit(0)
