# 石桥读剧馆交班服务

指导员装入领读稿并为甲乙两席发行提示卡。两席各自提交实际叫词。接收席可以用两条实际提示开办合读，领班交班后仍可结束旧班已开办的合读。场记员核收现场结果后签存，教师按原号复领分席场记。

## 运行

需要 Python 3.11 及标准库。服务只监听 `127.0.0.1`。

```sh
python3 -B -m desk.http_service serve --db rehearsal.sqlite --port 8765
python3 -B -m desk.http_service demo
python3 -B check_project.py
```

控制台导出的工程提供 `check_project.py`。直接运行完整 unittest 套件也可以使用 `python3 -B -m unittest discover -s tests -t . -v`。demo 使用临时数据库和系统分配的环回端口。`serve` 默认读取 `samples/rehearsal.json`，可以传入 `--seed`。种子含 `hall` 及 `sections`，每个剧段含 `section_id` 和 `text`。每场首次装入缺少的具名剧段及 S1，此后同路径重开沿用库内资料和当班。显式登记可更新剧段原稿，已发行卡仍保留发行时的文本。

## JSON HTTP

所有接口使用 `POST` 与 `Content-Type: application/json`。冒号后的字段类型为 JSON 字符串，`originals` 为字符串数组。每个请求可带 `hall`，其值须等于服务当前演练场。`seat` 为 `甲` 或 `乙`。具名原号和正文须非空，正文首尾字符原样保留。

| 路径 | 请求字段 | 结果 |
| --- | --- | --- |
| `/register_section` | `section_id`, `text` | 登记或更新剧段原稿 |
| `/read_section` | `section_id` | 领取库内剧段 |
| `/issue_card` | `section_id`, `seat`, `prompt_id`, `text` | 发行正式卡，卡号为 `prompt_id` |
| `/read_card` | `seat`, `prompt_id` | 领取适用席的正式卡 |
| `/list_seat_cards` | `seat` | 按卡号排列的可领清单 |
| `/current_shift` | `{}` | 当前班号 |
| `/call` | `seat`, `op_id`，另给 `text` 或 `joint_id` 之一 | 席端提交实叫或复领原结果 |
| `/open_joint` | `seat`, `op_id`, `originals` | 两个不同的实际提示号同班且在当前班时开办，`op_id` 成为合读原号 |
| `/settle_joint` | `joint_id` | 确定未叫，或复领已成立的实叫 |
| `/report` | `resource`, `op_id` | 交付席端结果的原号，场记查实后核收。资源为 `call` 或 `joint` |
| `/switch_shift` | `shift`, `op_id` | 正式交班并开下一班，返回 `old_shift` 和 `new_shift` |
| `/issue_record` | `shift`, `op_id` | 签存旧班。签成后同号复领原件，每班一个签发号 |
| `/lookup` | `resource`, `op_id` | 资源为 `call`、`joint`、`switch` 或 `record`。实叫与合读查询会把查实结果核收给场记 |

普通提示的实际 `prompt_id` 为叫词 `op_id`，合读的实际 `prompt_id` 为开办原号。合读实叫的 `op_id` 是首次实际投递的叫词操作号。其后同席投递均返回同一首执，已登记的投递号也可以查回该结果。实际提示号在同场唯一。开办重投复领原开办确认，查 `joint` 可以领终局。交班后的普通实叫使用新班，交班前已开办的合读使用两个原提示实际所属班次。

席端送出 `called` 或 `uncalled` 后，调用方用 `/report` 转交原号。例如 `{"resource":"call","op_id":"A"}`。这一步与席端提交分别持久化。遗漏转交时，`/lookup` 也能核收完整的原结果。调用 `/issue_record` 只检查已核收结果，不替调用方转交或查实缺失结果。旧班仍有可执行合读、已发生结果尚未核收，或目标班仍接纳新办时，签发返回 `pending` 和待核原因。提交前扣留时先保留投递请求，提交后失答时保留席端提交并省略转交。这两个顺序均可用公开接口重演。

成功和确定未叫返回 HTTP 200。待核返回 202，无此号为 404，合法请求的业务拒绝为 409，非法 JSON、字段或资源类别为 400。数据库临时忙返回 503 和 `pending`。叫词、开办、交班与签发分别维护原号，在各自类别内同号改参拒绝。已登记的待核请求可以同参续办。待核无实叫首执或签发首执。

## 实际计算及复盘

合读按照申请声明的来源顺序，以一个换行连接已实叫原文。来源依实际提示号查找，同文异号仍是两条事实。两席各有从 1 开始的整数席序，交班后继续计数。场记按实际班、席和整数席序列出 `prompt_id`、`text`、`sequence` 和 `originals`。空席为 `[]`。未叫、待核及复领不产生新实叫行。场记快照与签发首执一起保存。

样例中 A 是甲席的「灯亮了」，B 是乙席的「请入场」。乙开办 J 后交班，在新班先叫出同文 N，再投递 J。C1 签存件应有甲 A、乙 B 与 J，J 的席序为 3，正文为两段原文换行相接。C2 签存件只保留乙 N，席序为 2。demo 核对这组独立预期，输出单行 `POINTWISE_SCENARIO` JSON 及两个实际签存件。原回归也覆盖未转交的席端结果、确定未叫后迟到、同文跨班、初始化重开和历史场记复领。

## 分席试排

场记、甲席、乙席三端各自运行 `rehearsal_server.py` 并分别以 `REHEARSAL_ROLE` 为 `record`、`甲`、`乙`，各自独立存库。场记为当前班的一个教学项登记分席前已核收的共用实叫，两席持装单件装妥后即使场记停机也能办完本席单句与合读或交回，终局经 `/trial/report` 核收，签存件附终局 `trial`。全馆事前公布一种口径（缺省 `designated`，可用 `REHEARSAL_TRIAL_POLICY` 选定）。接口字段与办理约定见 TRIAL.md。`python3 -B trial_scenarios.py` 重放试排请求并检查实际签存，`--v1` 重跑普通签存及重开复领。
