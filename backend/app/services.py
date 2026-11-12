"""业务规则层：混凝土 28 天龄期备注的智能追加 / 更新。

规则：
- 空备注 -> 直接填入自动串；
- 已有备注且没有自动串 -> 换行追加自动串；
- 备注里已有自动串（历史格式或新格式）-> **用最新值原地替换那一行**，
  这样改标号 / 浇筑部位 / 施工日期后，备注不会停留在旧内容。

自动串统一格式（2026-10-20 起）：
  浇筑时间：D；浇筑标号：C30；浇筑部位：XXX；28天：D28
- 仅有标号：浇筑时间：D；浇筑标号：C30；28天：D28
- 都没有：浇筑时间：D；28天：D28
历史格式「浇筑：D，28天：D28」也能被识别并升级为新格式。
"""
import re
from datetime import date, timedelta
from typing import Optional

# 自动串的特征：以「浇筑」/「浇筑时间」开头，且同一行内出现「28天：」。
# 用户自己写的内容只要不构成这个形状就不会被改动。
_AUTO_LINE_RE = re.compile(r"^\s*浇筑(?:时间)?[:：].*28天[:：].*$")


def build_concrete_age_text(
    process_date: date,
    grade: Optional[str] = None,
    location: Optional[str] = None,
) -> str:
    """生成「浇筑时间：YYYY-MM-DD；浇筑标号：C30；浇筑部位：XXX；28天：YYYY-MM-DD」。"""
    mature = process_date + timedelta(days=28)
    parts = [f"浇筑时间：{process_date.isoformat()}"]
    if grade:
        parts.append(f"浇筑标号：{grade}")
    if location:
        parts.append(f"浇筑部位：{location}")
    parts.append(f"28天：{mature.isoformat()}")
    return "；".join(parts)


def merge_concrete_remarks(
    remarks: Optional[str],
    is_concrete: Optional[bool],
    process_date: Optional[date],
    grade: Optional[str] = None,
    location: Optional[str] = None,
) -> str:
    """按混凝土龄期规则合并备注，返回最终备注字符串。"""
    base = remarks or ""
    if not (is_concrete and process_date):
        return base

    text = build_concrete_age_text(process_date, grade, location)

    if not base.strip():
        return text

    lines = base.split("\n")
    auto_indexes = [i for i, line in enumerate(lines) if _AUTO_LINE_RE.match(line)]
    if auto_indexes:
        # 首个自动串原地替换为最新内容，多余的历史自动串直接清掉，避免同一份备注里出现两段龄期
        lines[auto_indexes[0]] = text
        for i in reversed(auto_indexes[1:]):
            del lines[i]
        return "\n".join(lines)

    return f"{base}\n{text}"
