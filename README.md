# 社区版画工坊套印服务

制版员按纸样录入目标版区和各张具名版片的覆盖。印工凭发行号装纸，查看建议或直接选片，按实际上墨推进纸面。收件员查验后发给接班人一个可追溯的成品号。三个服务使用 Python 3.11 标准库、环回 JSON HTTP 和独立 SQLite 文件。

## 一天的业务流程

1. 制版员保存试印稿。样例有目标区 1、2、3、4，版片 A 覆盖 1、2，B 覆盖 3、4，C 覆盖 1、3，D 覆盖 2、4，E 覆盖 1、4。保存合法新稿会切换当前修订。
2. 含重复版片号的录入被拒，当前稿保留。另一份只有覆盖 1、2、3 和 2、3、4 的稿件可保存，因没有完整套印方案而无法发行。
3. 指定修订校样并发行。主样例可由 A、B 或 C、D 印齐，首条见证为 A、B。发行单保留全部版片定义。
4. 印工将空白纸装到空闲工位。工位在卸纸前拒绝第二张纸，原纸可继续操作。
5. 空纸的建议包括 A、B、C、D。先选 E 会留下无法补齐的 2、3，纸面保持空白。实压 C 后再交旧建议 A 会重印 1，机旁拒绝且只留 C。
6. 收件员查验这张纸时收到未完成结果。印工仍可提交旧建议 D，补齐后建议为空。
7. 收件员签发固定成品。印工可以卸下成品纸或坏纸以释放工位。卸载保留原纸号、工位、版单和流水，纸号不能再次装入。
8. 换发工作稿后，在制纸仍沿用原发行。下一班在服务重开后按原成品号领到原版号和实际顺序 C、D。

## 运行

```sh
python3 -B check_project.py
python3 -B workshop.py
```

`check_project.py` 是物化后由控制台提供的标准回归入口，完整 unittest 套件也可用 `python3 -B -m unittest discover` 执行。演示每次在独立临时目录启动三个真实 HTTP 服务，从空库通过接口录入 `samples/workday.json`，退出时清理临时数据。

单独启动三个端时，在项目目录开三个终端。客户端连接 `127.0.0.1`。

```sh
python3 -B -m proof.http --db proof.sqlite3 --port 8081 --press http://127.0.0.1:8082
python3 -B -m press.http --db press.sqlite3 --port 8082 --proof http://127.0.0.1:8081
python3 -B -m finish.http --db finish.sqlite3 --port 8083 --press http://127.0.0.1:8082
```

初始化只建立所需的表及索引，重复启动保留用户录入、流水和成品。样例只由演示和测试通过录入入口提交。

## JSON HTTP 接口

POST 请求采用 JSON 对象。稿号、纸号、工位和版片号以 ASCII 字母或数字起始，最多 64 字符，后续允许 ASCII 字母、数字、点、横线和下划线。系统给修订、发行和成品分配正整数 ID。

| 服务 | 请求 | 成功结果 |
|---|---|---|
| 制版 | `POST /revisions`，`{"artwork_id":"river","target":[1,2],"plates":[{"plate_id":"A","regions":[1,2]}]}` | `201`，新修订 ID、稿号、归一化目标及版片 |
| 制版 | `GET /artworks/{artwork_id}/current` | `200`，稿号及当前修订 ID |
| 制版 | `POST /layouts`，`{"revision_id":1}` | `201`，`issue_id`、`revision_id`、`artwork_id`、`target`、`plates` 和 `witness` |
| 制版 | `GET /layouts/{issue_id}` | `200`，按原发行号交付相同冻结版单 |
| 制版 | `GET /layouts/{issue_id}/advice`，可加 `?sheet_id=P1` | `200`，`issue_id`、`sheet_id`、`covered` 和排序后的 `next_plates`。空白建议的 `sheet_id` 为 null |
| 机旁 | `POST /mounts`，`{"station_id":"bench","sheet_id":"P1","issue_id":1}` | `201`，纸号、工位、发行号及在机状态 |
| 机旁 | `GET /sheets/{sheet_id}` | `200`，绑定、冻结目标、顺序流水 `impressions` 和纸面 `surface`。可查看已卸纸 |
| 机旁 | `POST /impressions`，`{"sheet_id":"P1","plate_id":"A"}` | `201`，本次实压的 `sheet_id`、`issue_id`、`plate_id`、`sequence`、`regions` |
| 机旁 | `POST /unloads`，`{"station_id":"bench","sheet_id":"P1"}` | `200`，原绑定与已卸状态 |
| 交付 | `POST /products`，`{"sheet_id":"P1"}` | 首次 `201`，已签的同一在机纸重办为 `200`。返回 `product_id`、纸号、原发行号及实际 `impressions` |
| 交付 | `GET /products/{product_id}` | `200`，原成品及同序原据 |

纸面返回 `covered`、`remaining` 及按区号排序的 `counts`。流水和成品明细按 `sequence` 排列。建议是只读快照，印工交旧建议时仍提交版片号。

错误对象含 `error`，需要时附版片、当前纸号或缺失区等字段。未知稿件、修订、发行、纸、版片或成品返回 `404`。格式、重复版片和非法区号返回 `400`。校样无解 `no_exact_cover` 和余区无解 `no_continuation` 返回 `422`。工位冲突、已用纸号、错号卸载、卸后实压、纸版不符、印区冲突及完工未齐返回 `409`，分别使用 `station_occupied`、`sheet_already_used`、`wrong_current_sheet`、`sheet_not_mounted`、`sheet_issue_mismatch`、`region_conflict`、`unfinished` 等错误码。坏实压原据返回 `409 invalid_impressions`，无法取得上游快照返回 `502`。空闲工位上的卸纸请求返回 `409 station_empty`。

## 计算和提交边界

版区采用 1 至 16 的离散整数。空集合、布尔值、非整数及出界编号拒绝，区内重复编号归一。求解从最小未盖区开始，按版片号枚举完整落在余区的候选，余区为空即找到完整见证。候选始终使用整张版片的覆盖。建议列出所有仍可补齐的下一步，已齐纸返回空列表。

制版端保存原修订及冻结发行。机旁取得指定发行后将其与纸张固定绑定，在同一个机旁写事务内回放实压、核对并提交下一笔。在交付前，机旁在一个读事务内给出纸号、原版号、冻结目标与有序实压。交付端逐笔对号并统计区次数，再原子保存成品头及顺序明细。已齐纸的实压事实已经封闭，查验后的卸纸可以释放工位且不改写这些事实。

回归贯通真实 HTTP，并核对原修订、无解稿、入参拒绝、装卸纸、延迟提交的旧建议、死路候选、单片完工、未齐续印、复办以及换发重开后的原号与实际顺序。样例预期按版区和顺序独立核对。
