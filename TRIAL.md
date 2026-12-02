# 双席试排办理约定

指导员在当前班为一个教学项开分席试排，固定一条本班分席前已由场记核收的实叫。教学项号 `item_id` 在同场唯一。两席各持本席装单件。装妥后即使场记停机，任一席也能独立办完本席部分。交班后原试排仍归开单班。场记通过原 `/issue_record` 签存，原 `/lookup` 的 `record` 资源仍可按签发号复领。

## 运行

场记、甲席、乙席分别运行 `python3 -B rehearsal_server.py --db <各自库文件> --port <各自端口>`，分别设置 `REHEARSAL_ROLE` 为 `record`、`甲`、`乙`。缺省为 `record`。启动器仅监听环回，`GET /ready` 返回 `{"status":"ready"}`。装单件和席端终局可以由调用方在各端 HTTP 接口之间原样转送。调用方可扣留和重投回报。场记只认证对应教学项及对应席真实成立的原件，调用方自填的正文不能充作现场事实。

运行清单 `.pointwise-runtime.json` 使用版本 1，`kind` 为 `api`，`setup` 是准备命令数组，`start`、`verify`、`demo` 分别给出启动、核验和演示的 argv，`readiness_path` 为启动探测路径。现有清单可启动并核验普通业务。交付试排后，核验应覆盖试排并保留原回归，演示应展示实际办理结果。`python3 -B trial_scenarios.py --v1` 重跑普通签存及重开复领。实现试排后，`python3 -B trial_scenarios.py` 可重放试排请求并检查实际签存。

## 请求与结果

新增路径使用 POST JSON。`seat` 为 `甲` 或 `乙`。号、正文和不透明原件均为非空字符串，正文首尾原样保留。下表中 `shared` 是开单返回的完整共用实叫原执对象，`receipt` 是席端返回的实叫原执号，`terminal` 是本席全部结果已明确的原件，`ticket` 是本席装单件。

| 路径 | 办理处及请求字段 | 成功后可见结果 |
| --- | --- | --- |
| `/trial/policy` | 场记，空对象 | `policy` 为 `designated` 或 `teacher`。服务须选定并公布其中一种 |
| `/trial/open` | 场记，`shift`、`item_id`、`op_id`、`shared_op_id`。仅 `designated` 另给 `official_seat` | `shared` 原执和按 `甲`、`乙` 索引的 `tickets` |
| `/trial/install` | 席端，`seat`、`op_id`、`ticket` | 本席装妥确认 |
| `/trial/single` | 席端，`item_id`、`seat`、`op_id`、`text` | 固定 `op_id`、`text` 和 `receipt` |
| `/trial/joint` | 席端，`item_id`、`seat`、`op_id`、`originals`。数组依次为 `shared` 对象和本席单句 `receipt` | 固定 `op_id`、`text`、`receipt`、`originals` 和 `terminal`。`official` 表示此实叫在席端是否已成立正式示范 |
| `/trial/return` | 席端，`item_id`、`seat`、`op_id` | 交回本席尚未办的部分，返回 `terminal`。此前的实叫保留 |
| `/trial/receipt` | 席端，`item_id`、`seat`、`op_id` | 已成功的本席单句、合读或交回原结果，只读 |
| `/trial/report` | 场记，`item_id`、`seat`、`op_id`、`terminal` | 核收本席已成立的事实与终局，返回固定的核收结果 |
| `/trial/decide` | 场记，`item_id`、`op_id`、`seat`、`receipt`。明确选无时最后两项均为 JSON `null` | 教师点选的 `official` 结论 |
| `/trial/status` | 场记，`item_id` | 当前已知的 `trial` 对象，只读 |

每席至多实叫一条单句和一条合读。两席的短号可相同。合读正文为两次实叫原文依序用一个换行相接。匹配时以实际原执为准。实叫完毕或交回后，本席的缺余部分已有终局。迟到办理不能让已经交回的部分再实叫。原号同参重投先复领原结果。席端请求号按教学项与席位区分，场记请求号按各新增操作区分，普通业务仍使用原号约定。

`designated` 口径下，指定席实叫合读即成立正式示范，指定席交回且未做合读则为无示范。场记尚未核到指定席终局时对外显示待核。该口径下 `/trial/decide` 拒绝认定。`teacher` 口径下，教师可以选择任一已核收的实际合读，另一席仍欠报时也可选定。明确选无须等两席均核收。正式结论成立后，另一席迟到仍按实核收。再次首次请求改变或重新认定均冲突。

`trial` 含 `item_id`、`shared`、按席索引的 `seats` 和 `official`。尚未核收的一席值为 `null`。已核收的席含 `terminal`、`single`、`joint`，其中 `single` 和 `joint` 各为实叫行或 `null`。实叫行含 `op_id`、`text` 和 `receipt`，合读行另含 `originals`。`official` 为 `{"status":"pending"}`、`{"status":"none"}` 或 `{"status":"selected","seat":"甲","receipt":"原执号"}`。试排班的签存件把终局的 `trial` 作为附录，`lines` 继续列普通实叫。普通班旧签件保留原格式。

已交班时，欠席端终局或正式结论的 `/issue_record` 返回 HTTP 202，`reasons` 中分别以 `{"code":"trial_seat_unverified","seat":"乙"}` 和 `{"code":"trial_official_unresolved"}` 表示相应欠项。原有待核条件照旧。已核实才可点选的请求若仍欠相应一席回报，也返回 202。成功返回 200，改参、串席、同班另开、已交回后首次实叫和重复认定返回 409，未知引用返回 404，字段无效返回 400。

## 试排样例

场记核收甲的 U「开场」，在 S1 开 `entrance` 项。甲乙装妥后关闭场记。甲以 X 实叫「北门」，乙以 X 实叫「南门」。两席各以 J 合读。甲的原文是「开场」换行「北门」，乙的原文是「开场」换行「南门」。用甲的 X 原执办理乙 J 返回 409。乙 J 办成后重开可复领原执。

恢复场记并交班。先回报甲，暂留乙。指定乙时仍待核。教师点选时可先认甲，两种口径此时签存都还欠乙。补齐乙后，签存同时列两份 J，正式归属保持按事前口径成立的结果。另一次演练中甲只叫 X 后交回，乙未叫直接交回。欠乙回报时仍待核。核齐并完成正式结论后，签件保留甲 X，两席合读均未办，正式为无示范。
