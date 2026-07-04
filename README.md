# 今晚吃什么 🍚

选择每天晚上要吃的菜：随机抽取指定数量的家常菜，自动搭配互补（主料不重复、荤素平衡、烹饪方式多样），点击菜品查看菜谱与配图。

## 启动

```bash
pip install -r requirements.txt
python app.py
```

- 点菜页：<http://localhost:5000/>
- 管理页（手动添加菜）：<http://localhost:5000/admin>
- 回收站（恢复删除的菜）：<http://localhost:5000/trash>

首次启动会自动创建 `data.db` 并写入 11 道预置私房菜（不辣，每道菜配有一个"高级法餐风"洋气菜名），同时在 `static/images/` 生成配图。修改 `seed_data.py` 后删除 `data.db` 重启即可重建。

## 随机搭配规则

- **硬约束**：抽出的任意两道菜主料不重复
- **软约束**（凑不够时逐级放宽）：荤/素/汤 按比例搭配；烹饪方式尽量不重样
- **外带类**（食堂盲盒、山姆预制菜等）不受荤素配额限制，随缘出现
- 勾选「加主食（米饭）」后，结果和邮件里会多一份米饭（买菜清单自动加大米）
- 勾选「时间紧张（只要快手菜）」后，制作时间超过 30 分钟的菜自动排除
- 菜谱弹窗底部可给当天吃的菜打 1-5 星并写评语，自动记录时间；卡片显示平均星级

## 项目结构

| 文件 | 说明 |
|---|---|
| `app.py` | Flask 服务与 API |
| `database.py` | SQLite 建表 / 查询 / 随机搭配算法 |
| `seed_data.py` | 20 道预置菜谱数据 |
| `image_gen.py` | 本地生成菜品配图（SVG） |
| `static/index.html` | 点菜页 |
| `static/admin.html` | 管理页 |

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/dishes` | 全部菜品 |
| GET | `/api/dishes/<id>` | 菜品详情（食材 + 步骤） |
| GET | `/api/random?count=N` | 随机抽取 N 道互补的菜（1-10） |
| POST | `/api/dishes` | 添加菜品（管理页使用） |
| DELETE | `/api/dishes/<id>` | 删除菜品（软删除，进回收站） |
| POST | `/api/dishes/<id>/restore` | 从回收站恢复 |
| POST | `/api/dishes/<id>/favorite` | 标记/取消喜欢 `{"favorite": true}` |
| POST | `/api/dishes/<id>/ratings` | 记录当天评价 `{"stars": 1-5, "comment": "..."}` |
| GET | `/api/dishes/deleted` | 回收站列表 |
| POST | `/api/notify` | 把选好的菜单发送到邮箱 |

## 邮件通知配置

点菜完成后可一键把菜单（含做法和买菜清单）发到指定邮箱。首次使用需配置：

1. 复制 `email_config.example.json` 为 `email_config.json`（已在 .gitignore 中，不会被提交）
2. 填写 SMTP 服务器、发件邮箱和授权码（QQ/163 邮箱需在邮箱设置中开启 SMTP 并生成**授权码**，不是登录密码）
3. `default_recipient` 为默认收件人，页面上也可以临时填写其他收件邮箱

## 后续计划

- [ ] 接入 LLM API：输入菜名自动生成菜谱与配图（管理页已预留入口）
- [ ] 替换配图为真实照片 / AI 生成图（覆盖 `static/images/` 下同名文件即可，数据库无需改动）
