# -*- coding: utf-8 -*-
"""今晚吃什么 —— Flask 后端。

启动：python app.py
页面：http://localhost:5000/        点菜页
     http://localhost:5000/admin   管理页（手动添加菜）
"""
from flask import Flask, jsonify, request, send_from_directory

import database
import email_sender
from image_gen import generate_dish_image

app = Flask(__name__, static_folder="static", static_url_path="")

VALID_CATEGORIES = ("荤菜", "素菜", "汤", "外带")

# 勾选"加主食"时追加到邮件里的固定主食
RICE_DISH = {
    "name": "米饭",
    "fancy_name": "蒸汽艺术珍珠香米",
    "category": "主食",
    "cook_method": "蒸",
    "time_minutes": 40,
    "ingredients": [
        {"name": "大米", "is_main": True, "amount": "2杯"},
        {"name": "清水", "is_main": False, "amount": "米量1.2倍"},
    ],
    "recipe_steps": [
        "大米淘洗两遍。",
        "加水至没过米面一个指节。",
        "电饭煲标准模式煮熟，跳闸后再焖10分钟更松软。",
    ],
}


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/admin")
def admin():
    return send_from_directory(app.static_folder, "admin.html")


@app.get("/trash")
def trash():
    return send_from_directory(app.static_folder, "trash.html")


@app.get("/api/dishes")
def api_list_dishes():
    return jsonify(database.list_dishes())


@app.get("/api/dishes/<int:dish_id>")
def api_get_dish(dish_id):
    dish = database.get_dish(dish_id)
    if dish is None:
        return jsonify({"error": "菜品不存在"}), 404
    return jsonify(dish)


@app.get("/api/random")
def api_random():
    try:
        count = int(request.args.get("count", 4))
        max_time = request.args.get("max_time")
        max_time = int(max_time) if max_time else None
    except ValueError:
        return jsonify({"error": "count/max_time 必须是数字"}), 400
    if not 1 <= count <= 10:
        return jsonify({"error": "count 需在 1-10 之间"}), 400
    picked = database.pick_random_dishes(count, max_minutes=max_time)
    note = None
    if len(picked) < count:
        reason = f"（已排除超过{max_time}分钟的菜）" if max_time else ""
        note = f"菜品库不足以凑齐 {count} 道主料互不重复的菜{reason}，已选出 {len(picked)} 道"
    return jsonify({"requested": count, "dishes": picked, "note": note})


@app.delete("/api/dishes/<int:dish_id>")
def api_delete_dish(dish_id):
    """软删除：菜进回收站，可在 /trash 页面恢复。"""
    if not database.set_deleted(dish_id, True):
        return jsonify({"error": "菜品不存在"}), 404
    return jsonify({"ok": True})


@app.post("/api/dishes/<int:dish_id>/restore")
def api_restore_dish(dish_id):
    if not database.set_deleted(dish_id, False):
        return jsonify({"error": "菜品不存在"}), 404
    return jsonify({"ok": True})


@app.post("/api/dishes/<int:dish_id>/favorite")
def api_favorite_dish(dish_id):
    data = request.get_json(silent=True) or {}
    favorite = bool(data.get("favorite"))
    if not database.set_favorite(dish_id, favorite):
        return jsonify({"error": "菜品不存在"}), 404
    return jsonify({"ok": True, "favorite": favorite})


@app.post("/api/dishes/<int:dish_id>/ratings")
def api_add_rating(dish_id):
    """记录当天吃这道菜的评价。body: {stars: 1-5, comment?: "..."}"""
    data = request.get_json(silent=True) or {}
    stars = data.get("stars")
    if not isinstance(stars, int) or not 1 <= stars <= 5:
        return jsonify({"error": "stars 必须是 1-5 的整数"}), 400
    comment = (data.get("comment") or "").strip()
    if not database.add_rating(dish_id, stars, comment):
        return jsonify({"error": "菜品不存在"}), 404
    return jsonify(database.get_dish(dish_id)), 201


@app.get("/api/dishes/deleted")
def api_deleted_dishes():
    return jsonify(database.list_deleted_dishes())


@app.post("/api/notify")
def api_notify():
    """把选好的菜单发送到邮箱。body: {dish_ids: [...], recipient?: "xx@xx.com"}"""
    data = request.get_json(silent=True) or {}
    dish_ids = data.get("dish_ids") or []
    if not dish_ids:
        return jsonify({"error": "dish_ids 不能为空"}), 400

    dishes = [d for d in (database.get_dish(i) for i in dish_ids) if d]
    if not dishes:
        return jsonify({"error": "菜品不存在"}), 404
    if data.get("with_rice"):
        dishes.append(RICE_DISH)

    try:
        to_addr = email_sender.send_menu_email(dishes, data.get("recipient"))
    except email_sender.EmailNotConfigured as e:
        return jsonify({"error": str(e)}), 503
    except Exception as e:
        return jsonify({"error": f"发送失败：{e}"}), 500
    return jsonify({"ok": True, "recipient": to_addr})


@app.post("/api/dishes")
def api_add_dish():
    """管理页手动添加菜。配图自动生成占位插画；
    后续接入 LLM 生图后替换 static/images/ 下同名文件即可。"""
    data = request.get_json(silent=True) or {}

    name = (data.get("name") or "").strip()
    category = data.get("category")
    cook_method = (data.get("cook_method") or "").strip()
    ingredients = data.get("ingredients") or []
    steps = [s.strip() for s in (data.get("steps") or []) if s.strip()]

    if not name:
        return jsonify({"error": "菜名不能为空"}), 400
    if category not in VALID_CATEGORIES:
        return jsonify({"error": "分类必须是 荤菜/素菜/汤"}), 400
    if not cook_method:
        return jsonify({"error": "烹饪方式不能为空"}), 400
    if not any(i.get("is_main") for i in ingredients):
        return jsonify({"error": "至少需要一个主料（用于搭配去重）"}), 400
    if not steps:
        return jsonify({"error": "制作步骤不能为空"}), 400

    conn = database.get_conn()
    exists = conn.execute("SELECT is_deleted FROM dishes WHERE name = ?", (name,)).fetchone()
    if exists:
        conn.close()
        hint = "（在回收站里，可去回收站恢复）" if exists["is_deleted"] else ""
        return jsonify({"error": f"「{name}」已存在{hint}"}), 409

    emoji = (data.get("emoji") or "🍽️").strip() or "🍽️"
    fancy_name = (data.get("fancy_name") or "").strip() or None
    image_path = generate_dish_image(name, category, emoji, fancy_name=fancy_name)
    dish_id = database.insert_dish(
        conn,
        name=name,
        fancy_name=fancy_name,
        category=category,
        cook_method=cook_method,
        flavor=(data.get("flavor") or "").strip() or None,
        time_minutes=data.get("time_minutes") or None,
        image_path=image_path,
        steps=steps,
        ingredients=[
            {"name": (i.get("name") or "").strip(),
             "is_main": bool(i.get("is_main")),
             "amount": (i.get("amount") or "").strip() or None}
            for i in ingredients if (i.get("name") or "").strip()
        ],
    )
    conn.commit()
    conn.close()
    return jsonify(database.get_dish(dish_id)), 201


if __name__ == "__main__":
    database.init_db()
    app.run(host="127.0.0.1", port=5000, debug=False)
