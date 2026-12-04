# 制革鞣制台（tannbark）

**所属领域**：其它垂类 · 制革·鞣液封存与成革检选发运

主骨：生皮入池 → 浸酸测值 → 鞣液配方封存 → 鞣制场次结批 → 厚度检选 → 成革库位 → 裁样发运扣皮面积。

## 一键起栈

```bash
cd projects/28-tannbark
docker compose up -d --build
```

浏览器访问：`http://localhost:13240`

- 工段长：`tanner` / `bark-demo`
- 只读：`viewer` / `bark-demo`

## 本地开发

```bash
cd projects/28-tannbark
pip install -r requirements.txt
set TANNBARK_DB=data/tannbark.db
uvicorn app:app --port 13240 --reload
pytest -q
```

## 不变量

1. 未封存鞣液配方禁止开**正式**鞣制结批。
2. 未合格厚度检禁止裁样发运扣皮面积。
3. 外置 pH 计 / 浴温探头为具名空桩（`backend/ph_stub.py`、`backend/bath_temp_stub.py`）。

## tannbark-07 · 加脂计量争用

- 主链路：**同鼓次双席抢加脂计量落账**。取**乙路径**（影子草案升正）：请求先落影子草案，正式加脂区在升正前冻结，齐套后原子迁入正式区；甲路径（同事务直写正式区）弃用，两路不得并用。
- 互斥名：**加脂鼓次互斥**。同鼓次并发双席，恰一方升正，败方只留争用痕（`fat_contention`），正式区不加行。
- 落库边界（可断言）：同鼓次正式加脂行恰 1（`ux_fat_formal_per_drum` 唯一索引）；转鼓负荷 `formal_rows` 与正式行同源。
- 对账口径：总览「已加脂」只计 `zone='formal'`；草案与争用痕分列，不抬高已加脂计数。
- 取舍段完整口径见 `backend/fat_policy.py` 文件头。

并发复现：

```bash
python3 scripts/race_tb_f07_fat.py --base http://127.0.0.1:13240 --drum DRUM-07-R
```

测试：`tests/tb_f07_fat_race.py`、`tests/tb_f07_mirage_fat.py`、`tests/tb_f07_race_fat.py`。
