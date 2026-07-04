# -*- coding: utf-8 -*-
"""SQLite 数据库：建表、种子数据灌入、查询与写入。"""
import json
import os
import random
import sqlite3

from image_gen import generate_dish_image
from seed_data import DISHES

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS dishes (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL UNIQUE,
    fancy_name    TEXT,                     -- 高级法餐风菜名
    category      TEXT NOT NULL,            -- 荤菜 / 素菜 / 汤
    cook_method   TEXT NOT NULL,            -- 炖 / 炒 / 蒸 / 烧 ...
    flavor        TEXT,                     -- 咸鲜 / 酸甜 / 清淡 ...
    time_minutes  INTEGER,
    image_path    TEXT,
    recipe_steps  TEXT NOT NULL DEFAULT '[]',   -- JSON 数组
    is_favorite   INTEGER NOT NULL DEFAULT 0,   -- 喜欢标记
    is_deleted    INTEGER NOT NULL DEFAULT 0,   -- 软删除（回收站）
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS ingredients (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dish_ingredients (
    dish_id       INTEGER NOT NULL REFERENCES dishes(id) ON DELETE CASCADE,
    ingredient_id INTEGER NOT NULL REFERENCES ingredients(id),
    is_main       INTEGER NOT NULL DEFAULT 0,
    amount        TEXT,
    PRIMARY KEY (dish_id, ingredient_id)
);

CREATE TABLE IF NOT EXISTS ratings (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    dish_id    INTEGER NOT NULL REFERENCES dishes(id) ON DELETE CASCADE,
    stars      INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 5),
    comment    TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _migrate(conn):
    """老库升级：补齐后加的字段。"""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(dishes)")}
    for col in ("is_favorite", "is_deleted"):
        if col not in cols:
            conn.execute(f"ALTER TABLE dishes ADD COLUMN {col} INTEGER NOT NULL DEFAULT 0")
    conn.commit()


def init_db():
    """建表；若 dishes 为空则灌入种子数据并生成配图。"""
    conn = get_conn()
    conn.executescript(SCHEMA)
    _migrate(conn)
    count = conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]
    if count == 0:
        for dish in DISHES:
            image_path = generate_dish_image(dish["name"], dish["category"], dish["emoji"],
                                             fancy_name=dish.get("fancy_name"))
            insert_dish(
                conn,
                name=dish["name"],
                fancy_name=dish.get("fancy_name"),
                category=dish["category"],
                cook_method=dish["cook_method"],
                flavor=dish["flavor"],
                time_minutes=dish["time_minutes"],
                image_path=image_path,
                steps=dish["steps"],
                ingredients=[
                    {"name": n, "is_main": m, "amount": a}
                    for (n, m, a) in dish["ingredients"]
                ],
            )
        conn.commit()
        print(f"已初始化数据库并写入 {len(DISHES)} 道菜。")
    conn.close()


def insert_dish(conn, *, name, category, cook_method, flavor, time_minutes,
                image_path, steps, ingredients, fancy_name=None):
    """写入一道菜及其食材，返回 dish_id。ingredients: [{name, is_main, amount}]"""
    cur = conn.execute(
        """INSERT INTO dishes (name, fancy_name, category, cook_method, flavor, time_minutes,
                               image_path, recipe_steps)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (name, fancy_name, category, cook_method, flavor, time_minutes,
         image_path, json.dumps(steps, ensure_ascii=False)),
    )
    dish_id = cur.lastrowid
    for ing in ingredients:
        conn.execute("INSERT OR IGNORE INTO ingredients (name) VALUES (?)", (ing["name"],))
        ing_id = conn.execute(
            "SELECT id FROM ingredients WHERE name = ?", (ing["name"],)
        ).fetchone()[0]
        conn.execute(
            """INSERT OR REPLACE INTO dish_ingredients
               (dish_id, ingredient_id, is_main, amount) VALUES (?, ?, ?, ?)""",
            (dish_id, ing_id, 1 if ing.get("is_main") else 0, ing.get("amount")),
        )
    return dish_id


def _dish_row_to_dict(row):
    return {
        "id": row["id"],
        "name": row["name"],
        "fancy_name": row["fancy_name"],
        "category": row["category"],
        "cook_method": row["cook_method"],
        "flavor": row["flavor"],
        "time_minutes": row["time_minutes"],
        "image_path": row["image_path"],
        "is_favorite": bool(row["is_favorite"]),
        "is_deleted": bool(row["is_deleted"]),
    }


def list_dishes():
    """在架菜品，喜欢的排前面，附带评分统计。"""
    conn = get_conn()
    rows = conn.execute(
        """SELECT d.*, AVG(r.stars) AS avg_stars, COUNT(r.id) AS rating_count
           FROM dishes d LEFT JOIN ratings r ON r.dish_id = d.id
           WHERE d.is_deleted = 0
           GROUP BY d.id
           ORDER BY d.is_favorite DESC,
                    CASE d.category WHEN '荤菜' THEN 0 WHEN '素菜' THEN 1 ELSE 2 END, d.id"""
    ).fetchall()
    dishes = []
    for r in rows:
        d = _dish_row_to_dict(r)
        d["avg_stars"] = round(r["avg_stars"], 1) if r["avg_stars"] is not None else None
        d["rating_count"] = r["rating_count"]
        dishes.append(d)
    for d in dishes:
        d["main_ingredients"] = _main_ingredient_names(conn, d["id"])
    conn.close()
    return dishes


def list_deleted_dishes():
    """回收站里的菜。"""
    conn = get_conn()
    rows = conn.execute("SELECT * FROM dishes WHERE is_deleted = 1 ORDER BY id").fetchall()
    dishes = [_dish_row_to_dict(r) for r in rows]
    conn.close()
    return dishes


def set_deleted(dish_id, deleted):
    """软删除 / 恢复。返回是否找到该菜。"""
    conn = get_conn()
    cur = conn.execute(
        "UPDATE dishes SET is_deleted = ? WHERE id = ?", (1 if deleted else 0, dish_id)
    )
    conn.commit()
    conn.close()
    return cur.rowcount > 0


def set_favorite(dish_id, favorite):
    """标记 / 取消喜欢。返回是否找到该菜。"""
    conn = get_conn()
    cur = conn.execute(
        "UPDATE dishes SET is_favorite = ? WHERE id = ? AND is_deleted = 0",
        (1 if favorite else 0, dish_id),
    )
    conn.commit()
    conn.close()
    return cur.rowcount > 0


def get_dish(dish_id):
    conn = get_conn()
    row = conn.execute("SELECT * FROM dishes WHERE id = ?", (dish_id,)).fetchone()
    if row is None:
        conn.close()
        return None
    dish = _dish_row_to_dict(row)
    dish["recipe_steps"] = json.loads(row["recipe_steps"])
    dish["ingredients"] = [
        {"name": r["name"], "is_main": bool(r["is_main"]), "amount": r["amount"]}
        for r in conn.execute(
            """SELECT i.name, di.is_main, di.amount
               FROM dish_ingredients di JOIN ingredients i ON i.id = di.ingredient_id
               WHERE di.dish_id = ? ORDER BY di.is_main DESC, i.id""",
            (dish_id,),
        ).fetchall()
    ]
    dish["ratings"] = [
        {"stars": r["stars"], "comment": r["comment"], "created_at": r["created_at"]}
        for r in conn.execute(
            "SELECT stars, comment, created_at FROM ratings WHERE dish_id = ? ORDER BY id DESC",
            (dish_id,),
        ).fetchall()
    ]
    conn.close()
    return dish


def add_rating(dish_id, stars, comment):
    """给一道菜记一条当天的评分，返回是否成功（菜不存在返回 False）。"""
    conn = get_conn()
    exists = conn.execute("SELECT 1 FROM dishes WHERE id = ?", (dish_id,)).fetchone()
    if not exists:
        conn.close()
        return False
    conn.execute(
        "INSERT INTO ratings (dish_id, stars, comment) VALUES (?, ?, ?)",
        (dish_id, stars, comment or None),
    )
    conn.commit()
    conn.close()
    return True


def _main_ingredient_names(conn, dish_id):
    return [
        r["name"]
        for r in conn.execute(
            """SELECT i.name FROM dish_ingredients di
               JOIN ingredients i ON i.id = di.ingredient_id
               WHERE di.dish_id = ? AND di.is_main = 1""",
            (dish_id,),
        ).fetchall()
    ]


def pick_random_dishes(count, max_minutes=None):
    """随机抽取 count 道互补的菜。

    硬约束：任意两道菜的主料不重复（始终保留）；
           max_minutes 给定时排除制作时间超过它的菜（时间未知的保留）。
    软约束（凑不够时逐级放宽）：
      1. 荤/素/汤 按比例搭配（约一半荤菜，N>=3 时带一个汤）
      2. 烹饪方式尽量不重样
    """
    dishes = list_dishes()
    if max_minutes is not None:
        dishes = [d for d in dishes
                  if d["time_minutes"] is None or d["time_minutes"] <= max_minutes]
    random.shuffle(dishes)

    quota = _category_quota(count)

    for relax_level in (0, 1, 2):  # 0=全部约束 1=放宽烹饪方式 2=再放宽荤素比例
        picked, used_mains, used_methods, cat_count = [], set(), set(), {}
        for d in dishes:
            if len(picked) >= count:
                break
            mains = set(d["main_ingredients"])
            if mains & used_mains:
                continue  # 硬约束：主料不重复
            if relax_level < 1 and d["cook_method"] in used_methods:
                continue
            if (relax_level < 2 and d["category"] in quota
                    and cat_count.get(d["category"], 0) >= quota[d["category"]]):
                continue  # 荤/素/汤按配额；其他分类（如外带）不受配额限制
            picked.append(d)
            used_mains |= mains
            used_methods.add(d["cook_method"])
            cat_count[d["category"]] = cat_count.get(d["category"], 0) + 1
        if len(picked) >= count:
            return picked
    return picked  # 池子不够大时，返回能凑到的最多数量


def _category_quota(count):
    soup = 1 if count >= 3 else 0
    meat = max(1, round((count - soup) * 0.55))
    veg = count - soup - meat
    return {"荤菜": meat, "素菜": max(veg, 0), "汤": soup}


if __name__ == "__main__":
    init_db()
