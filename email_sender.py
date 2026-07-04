# -*- coding: utf-8 -*-
"""发送"今晚菜单"邮件。

配置文件：email_config.json（已加入 .gitignore，不会提交）。
参照 email_config.example.json 填写，QQ/163 等国内邮箱需使用 SMTP 授权码而非登录密码。
"""
import json
import os
import smtplib
from datetime import date
from email.header import Header
from email.mime.text import MIMEText
from email.utils import formataddr

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "email_config.json")

REQUIRED_FIELDS = ("smtp_host", "smtp_port", "sender_email", "sender_password")

CATEGORY_COLORS = {"荤菜": "#e0703f", "素菜": "#5a9e4b", "汤": "#3f7fb5",
                   "外带": "#8a6fd1", "主食": "#b08d57"}


class EmailNotConfigured(Exception):
    pass


def load_config():
    if not os.path.exists(CONFIG_PATH):
        raise EmailNotConfigured(
            "尚未配置邮箱：请把 email_config.example.json 复制为 email_config.json 并填写 "
            "SMTP 服务器、发件邮箱和授权码。"
        )
    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    missing = [k for k in REQUIRED_FIELDS if not cfg.get(k)]
    if missing:
        raise EmailNotConfigured(f"email_config.json 缺少字段：{', '.join(missing)}")
    return cfg


def build_html(dishes):
    today = date.today().strftime("%Y年%m月%d日")
    rows = []
    for d in dishes:
        color = CATEGORY_COLORS.get(d["category"], "#7a5fb5")
        mains = "、".join(i["name"] for i in d["ingredients"] if i["is_main"])
        others = "、".join(i["name"] for i in d["ingredients"] if not i["is_main"])
        steps = "".join(
            f'<li style="margin:4px 0;line-height:1.7">{s}</li>' for s in d["recipe_steps"]
        )
        fancy = (
            f'<div style="font-size:12px;color:#b08d57;font-style:italic;'
            f'font-family:Georgia,serif;margin:2px 0 6px">&#10022; {d["fancy_name"]}</div>'
        ) if d.get("fancy_name") else ""
        rows.append(f"""
        <div style="background:#fff;border-radius:12px;padding:18px 22px;margin-bottom:14px;
                    border:1px solid #f0e6d8">
          <div style="font-size:18px;font-weight:bold;color:#3d3229;margin-bottom:2px">
            {d['name']}
            <span style="font-size:12px;font-weight:normal;color:{color};
                         background:{color}18;padding:2px 10px;border-radius:99px;margin-left:8px">
              {d['category']}</span>
            <span style="font-size:12px;font-weight:normal;color:#9a8c7d;margin-left:6px">
              {d['cook_method']} · 约{d['time_minutes'] or '?'}分钟</span>
          </div>
          {fancy}
          <div style="font-size:13px;color:#3d3229;margin:6px 0">
            <b>主料：</b>{mains or '—'}
            {f'&nbsp;&nbsp;<span style="color:#9a8c7d">辅料：{others}</span>' if others else ''}
          </div>
          <details>
            <summary style="font-size:13px;color:#e0703f;cursor:pointer">查看做法</summary>
            <ol style="font-size:13px;color:#3d3229;padding-left:20px;margin:8px 0 0">{steps}</ol>
          </details>
        </div>""")

    # 汇总买菜清单（去重）
    shopping = []
    seen = set()
    for d in dishes:
        for i in d["ingredients"]:
            if i["name"] not in seen:
                seen.add(i["name"])
                amt = f'（{i["amount"]}）' if i.get("amount") else ""
                shopping.append(f"{i['name']}{amt}")
    shopping_html = "、".join(shopping)

    return f"""
    <div style="max-width:640px;margin:0 auto;font-family:'Microsoft YaHei','PingFang SC',sans-serif;
                background:#faf6f0;padding:28px 20px;border-radius:16px">
      <h2 style="color:#3d3229;margin:0 0 4px">🍚 今天的菜选好啦！</h2>
      <p style="color:#9a8c7d;font-size:13px;margin:0 0 20px">{today} · 共 {len(dishes)} 道菜，主料互不重复，荤素搭配</p>
      {''.join(rows)}
      <div style="background:#fdeee4;border-radius:12px;padding:14px 20px;margin-top:6px">
        <div style="font-size:14px;font-weight:bold;color:#e0703f;margin-bottom:4px">🧺 买菜清单</div>
        <div style="font-size:13px;color:#3d3229;line-height:1.9">{shopping_html}</div>
      </div>
      <p style="color:#c4b8ab;font-size:11px;text-align:center;margin:18px 0 0">
        来自「今晚吃什么」随机点菜服务</p>
    </div>"""


def send_menu_email(dishes, recipient=None):
    """发送菜单邮件，返回实际收件地址。dishes 为 database.get_dish() 的完整字典列表。"""
    cfg = load_config()
    to_addr = (recipient or "").strip() or cfg.get("default_recipient", "").strip()
    if not to_addr:
        raise EmailNotConfigured("未指定收件邮箱：页面填写一个，或在 email_config.json 里配置 default_recipient。")

    names = "、".join(d["name"] for d in dishes)
    msg = MIMEText(build_html(dishes), "html", "utf-8")
    msg["Subject"] = Header(f"🍚 今晚吃：{names}", "utf-8")
    msg["From"] = formataddr((str(Header("今晚吃什么", "utf-8")), cfg["sender_email"]))
    msg["To"] = to_addr

    port = int(cfg["smtp_port"])
    use_ssl = cfg.get("use_ssl", port == 465)
    if use_ssl:
        server = smtplib.SMTP_SSL(cfg["smtp_host"], port, timeout=15)
    else:
        server = smtplib.SMTP(cfg["smtp_host"], port, timeout=15)
        server.starttls()
    try:
        server.login(cfg["sender_email"], cfg["sender_password"])
        server.sendmail(cfg["sender_email"], [to_addr], msg.as_string())
    finally:
        server.quit()
    return to_addr
