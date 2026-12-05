#!/usr/bin/env python3
"""
SEO 基础层注入器
------------------------------------------------------------
现状（已实测）：
  · 61 个 SPA 壳的 <title> 全是「廖嘉怡｜作品集」，/ 与 /methods 完全撞车
  · 全站 canonical = 0，og:title = 1（只有 demos 手写的那页）
  · 页面真实标题由 React 运行时用 document.title 设置，爬虫不执行 JS 看不到

做法（与 inject.py 同一思路：只做加法，不碰 bundle）：
  1) 按路径规则算出该页应有的 title / description / canonical
  2) 就地改写已有 <title>，没有就插一个
  3) 补齐 meta description、canonical、og:*, twitter:*，用固定标记防重复
  4) /methods 未设运行时标题 → 单独给它一个不撞车的值

可重复运行：所有插入段用 <!-- seo-layer --> 标记包裹，第二次运行直接替换。
"""
import json
import re
from pathlib import Path

# 脚本在 <repo>/demos/_layer/，仓库根要往上三层
ROOT = Path(__file__).resolve().parents[2]
SITE = "https://liaoj9200-stack.github.io"

MAP = json.loads((Path(__file__).resolve().parent / "_map.json").read_text(encoding="utf-8"))

MARK_A = "<!-- seo-layer:start -->"
MARK_B = "<!-- seo-layer:end -->"

# 各路由的标题与描述（title 末尾统一带品牌，但首页/专题页自己带）
ROUTES = {
    "": ("廖嘉怡｜AI 产品 · 作品集",
         "廖嘉怡的产品作品集：AI 内容工作台、口播模板工作台、多助手协作与客服 AI 员工等真实项目，含 PRD、原型与可上手 demo。"),
    "methods": ("方法与工作流｜廖嘉怡",
                "把反复遇到的问题写成下次可以照着检查的方法：35 条可复用方法，覆盖需求判断、工作流设计、交付验收与风险边界。"),
    "work": ("全部项目｜廖嘉怡",
             "54 个项目与练习的完整索引，按产品、内容生产、系统与视觉分类，每条都标注证据等级与尚未验证的边界。"),
    "about": ("关于我｜廖嘉怡",
              "广工市场营销 2028 届，四段 B/C 端实习：太擎智能、探迹科技、美团 AI NoCode、宜事旅游。专注 AI 产品与企业 AI 场景落地。"),
    "resume": ("简历｜廖嘉怡",
               "廖嘉怡的在线简历：AI 产品方向，含实习经历、项目成果与技能栈，可直接下载 PDF。"),
    "colophon": ("来源与许可｜廖嘉怡",
                 "作品集里素材的来源、许可与使用边界说明。"),
    "demos": ("可上手项目｜廖嘉怡",
              "不用注册、打开即点的原型与工作流图：映序视频编排工作台、多助手协作人工门、客服 AI 与多 Agent 工作流逐步图、泳池交互视觉。"),
    "pool-study": ("泳池交互研究｜廖嘉怡",
                   "一次关于「动效与可读性冲突」的视觉研究：可交互水面、文字底板与对比度实测过程。"),
}


def route_of(rel: str):
    """把相对路径映射到 ROUTES 的 key。"""
    if rel == "index.html":
        return ""
    # work/<slug>/index.html
    m = re.match(r"^(?:work/)?([a-z0-9\-]+)/index\.html$", rel)
    if m:
        seg = m.group(1)
        if rel.startswith("work/") and seg in MAP:
            return "work/" + seg
        if seg in ROUTES:
            return seg
        return seg
    return None


def build(rel: str):
    key = route_of(rel)
    if key is None:
        return None

    if rel == "index.html":
        url = SITE + "/"
    else:
        url = SITE + "/" + rel[: -len("index.html")]

    if key.startswith("work/") and key[5:] in MAP:
        name = MAP[key[5:]]
        title = f"{name}｜廖嘉怡"
        desc = f"{name}：项目背景、我做了什么、判断依据与尚未验证的边界。廖嘉怡的产品作品集项目页。"
    elif key in ROUTES:
        title, desc = ROUTES[key]
    else:
        title = "廖嘉怡｜作品集"
        desc = ROUTES[""]["1"]

    return {"title": title, "desc": desc, "url": url}


def inject_html(html: str, meta) -> str:
    t = meta["title"].replace('"', "&quot;")
    d = meta["desc"].replace('"', "&quot;")
    u = meta["url"]

    block = f"""{MARK_A}
<title>{t}</title>
<meta name="description" content="{d}" />
<link rel="canonical" href="{u}" />
<meta property="og:type" content="website" />
<meta property="og:site_name" content="廖嘉怡 · 作品集" />
<meta property="og:title" content="{t}" />
<meta property="og:description" content="{d}" />
<meta property="og:url" content="{u}" />
<meta property="og:locale" content="zh_CN" />
<meta name="twitter:card" content="summary_large_image" />
<meta name="twitter:title" content="{t}" />
<meta name="twitter:description" content="{d}" />
{MARK_B}"""

    # 已有 seo-layer → 整体替换
    if MARK_A in html and MARK_B in html:
        html = re.sub(re.escape(MARK_A) + r".*?" + re.escape(MARK_B), block, html, flags=re.S)
        return html

    # 删掉原来的 <title>（避免出现两个），插图右移一点排版用
    html = re.sub(r"\s*<title>[^<]*</title>", "", html, count=1)
    # 插在 </head> 前
    if "</head>" in html:
        html = html.replace("</head>", block + "\n</head>", 1)
    return html


def main():
    done, skipped = 0, 0
    for p in sorted(ROOT.rglob("index.html")):
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith("demos/"):
            continue
        txt = io_read(p)
        if 'id="root"' not in txt:
            skipped += 1
            continue
        meta = build(rel)
        if not meta:
            skipped += 1
            continue
        new = inject_html(txt, meta)
        if new != txt:
            io_write(p, new)
            done += 1
    print(f"写入 {done} 页，跳过 {skipped} 页")


def io_read(p: Path) -> str:
    with p.open("r", encoding="utf-8", errors="ignore", newline="") as f:
        return f.read()


def io_write(p: Path, s: str):
    # 保留原换行风格，避免整文件被判重写
    nl = "\r\n" if "\r\n" in s else "\n"
    s = s.replace("\r\n", "\n").replace("\n", nl)
    with p.open("w", encoding="utf-8", newline="") as f:
        f.write(s)


if __name__ == "__main__":
    main()