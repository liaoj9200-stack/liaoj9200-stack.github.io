#!/usr/bin/env python3
"""
作品集增强层注入器
------------------------------------------------------------
把可读性 CSS 与「可上手项目」入口注入到各路由的 SPA 壳。

设计约束：
  仓库里只有 Vite 压缩产物，没有 React 源码，因此不能改组件。
  所有改动都必须是「不进入 #root」的加法，避免 React 协调时
  因为多出一个节点而报错或把它删掉。

  1) CSS  —— 作为 <link> 放在主样式表之后，靠「同权重后来居上」覆盖
  2) 入口 —— 追加到 <body> 末尾的 fixed 元素，完全在 React 根容器外

可重复运行：脚本用固定标记判断是否已注入，不会重复插入。
"""
import re
from pathlib import Path

# 脚本位于 <repo>/demos/_layer/inject.py，仓库根在往上三层
ROOT = Path(__file__).resolve().parents[2]

# 需要注入的页面：自动发现所有 SPA 壳（含 55 个项目详情页）
# 排除 demos/ 下自己的独立页，避免自我注入
def discover_shells() -> list[Path]:
    out = []
    for p in sorted(ROOT.rglob("index.html")):
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith("demos/"):
            continue
        # 只处理引用了主 bundle 的 SPA 壳
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if "/assets/index-" in txt and 'id="root"' in txt:
            out.append(p)
    return out

MARK_CSS = "<!-- portfolio-layer:css -->"
MARK_JS = "<!-- portfolio-layer:demos -->"

CSS_LINK = (
    MARK_CSS
    + '\n    <link rel="stylesheet" href="/demos/_layer/readability.css" />'
)

DEMO_ENTRY = MARK_JS + """
    <script>
      /* 「可上手项目」入口 —— 追加在 #root 之外，不参与 React 渲染 */
      (function () {
        function mount() {
          if (document.querySelector('.demo-fab')) return;
          var a = document.createElement('a');
          a.className = 'demo-fab';
          a.href = '/demos/';
          a.setAttribute('aria-label', '打开可上手项目：7 件可直接点开操作的产品原型');
          a.innerHTML =
            '<span class="demo-fab__dot"></span>' +
            '<span class="demo-fab__txt">7 件可点原型<em>打开即用</em></span>' +
            '<span class="demo-fab__arrow">&#8599;</span>';
          document.body.appendChild(a);
        }
        if (document.readyState === 'loading') {
          document.addEventListener('DOMContentLoaded', mount, { once: true });
        } else {
          mount();
        }
      })();
    </script>"""

FAB_CSS = """
/* 追加到可读性样式表末尾：可上手项目浮动入口 */
.demo-fab{
  position:fixed; left:22px; bottom:22px; z-index:60;
  display:inline-flex; align-items:center; gap:9px;
  padding:10px 15px 10px 13px;
  background:rgba(246,243,235,.96);
  border:1px solid rgba(31,111,122,.42); border-radius:999px;
  box-shadow:0 6px 22px rgba(22,25,26,.16);
  text-decoration:none; color:#174f57;
  font:600 13px/1.2 "Noto Serif SC","Songti SC",serif;
  backdrop-filter:blur(8px);
  transition:transform .2s cubic-bezier(.22,.61,.36,1),box-shadow .2s,border-color .2s;
}
.demo-fab:hover,.demo-fab:focus-visible{
  transform:translateY(-2px); border-color:#1f6f7a;
  box-shadow:0 10px 28px rgba(22,25,26,.22);
}
.demo-fab__dot{
  width:7px;height:7px;border-radius:50%;background:#1f6f7a;flex:none;
  box-shadow:0 0 0 3px rgba(31,111,122,.18);
  animation:demo-fab-pulse 2.4s ease-in-out infinite;
}
@keyframes demo-fab-pulse{0%,100%{opacity:.45}50%{opacity:1}}
.demo-fab__txt em{font-style:normal;color:#c4572e;margin-left:5px}
.demo-fab__arrow{font-size:13px;opacity:.8}
@media(max-width:640px){
  .demo-fab{left:14px;bottom:14px;padding:9px 13px;font-size:12px}
}
@media(prefers-reduced-motion:reduce){
  .demo-fab{transition:none}
  .demo-fab__dot{animation:none}
}
"""


def inject(path: Path) -> str:
    """注入到单个壳文件，返回状态描述。

    注意：必须用 newline="" 读写，保留文件原有的换行符。
    否则 Python 在 Windows 上会把 LF 统一成 CRLF，导致
    「只加了几行」变成「整个文件重写」的噪音 diff。
    """
    if not path.exists():
        return "missing"

    with path.open("r", encoding="utf-8", newline="") as f:
        html = f.read()
    original = html

    # 沿用文件已有的换行风格（多数壳是 CRLF）
    nl = "\r\n" if "\r\n" in html else "\n"

    # --- 1. CSS：插到主样式表之后 ---
    if MARK_CSS not in html:
        m = re.search(r'[ \t]*<link[^>]*href="/assets/index-[^"]+\.css"[^>]*>', html)
        if not m:
            return "no-css-anchor"
        html = html[: m.end()] + nl + "    " + CSS_LINK + html[m.end() :]

    # --- 2. 入口脚本：插到 </body> 之前 ---
    if MARK_JS not in html:
        if "</body>" not in html:
            return "no-body-end"
        block = DEMO_ENTRY.replace("\n", nl)
        html = html.replace("</body>", block + nl + "  </body>", 1)

    if html == original:
        return "already"

    with path.open("w", encoding="utf-8", newline="") as f:
        f.write(html)
    return "injected"


def main() -> None:
    # 先把浮动入口样式追加进 readability.css（幂等：按标记检测）
    css_file = ROOT / "demos/_layer/readability.css"
    css = css_file.read_text(encoding="utf-8")
    if ".demo-fab{" not in css:
        css_file.write_text(css.rstrip() + "\n" + FAB_CSS, encoding="utf-8")
        print("CSS  : 已追加 .demo-fab 样式")
    else:
        print("CSS  : .demo-fab 样式已存在，跳过")

    print("-" * 52)
    shells = discover_shells()
    stats = {"injected": 0, "already": 0, "missing": 0}
    failures = []
    for p in shells:
        status = inject(p)
        stats[status] = stats.get(status, 0) + 1
        if status not in ("injected", "already"):
            failures.append((p, status))

    rel_root = ROOT
    print(f"发现 SPA 壳：{len(shells)} 个")
    print(f"  本次注入：{stats['injected']}")
    print(f"  已存在跳过：{stats['already']}")
    if failures:
        print("  失败：")
        for p, s in failures:
            print(f"    {p.relative_to(rel_root)} -> {s}")
    else:
        print("  失败：0")
    print("-" * 52)
    print("全部页面已处理。")


if __name__ == "__main__":
    main()