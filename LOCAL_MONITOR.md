# 离线插话返听

制作端给一位冻结听者签发一个连续原拍窗。助播在独立返听端实收后，可在制作端停机、返听端重开后继续用该实收号。每个试听请求提供一支本站插话麦在窗内逐拍的样点，以及贴窗前一拍的实际本地样点。各次试听独立。

## HTTP 接口

三个入口都接收 JSON 对象。拍窗包含起拍和止拍，顺序沿用原录制。录制号和听者沿用开录时的冻结身份。

| 服务与入口 | 请求 | 成功响应 |
| --- | --- | --- |
| 制作端 `POST /local-monitor/issue` | `recording_id`、`listener`、`start_beat`、`end_beat` | `status: ok` 和 `package` |
| 返听端 `POST /local-monitor/receive` | `package`，原样传入所签的完整听包 | `status: ok`、`package_id`、`receipt_id` |
| 返听端 `POST /local-monitor/listen` | `receipt_id`、`local_samples`、`previous_local_sample` | `status: ok`、`receipt_id`、`package_id`、`recording_id`、`listener`、`beats`、`samples` |

听包的外层字段包含 `package_id`、`recording_id`、`listener`、`start_beat`、`end_beat`，另带 `body` 对象。`body` 只交付成声所需的资料，包外携带件号、出处和所需的格式标识。比较正文时按 JSON 内容比较，忽略键的顺序与排版。两个同拍数的窗在所有合法本地输入下若逐拍等声，正文须相同。可听差异须能在试听中兑现。等声包仍各自保留录制和拍窗出处。

`local_samples` 按窗内原拍顺序各给一个值。它的元素及 `previous_local_sample` 都是 −2147483648 至 2147483647 的 JSON 整数。布尔值和小数均不属于样点。`beats` 和 `samples` 依序给出实际用件的原拍和声音。

窗内冻片或所需的棚端前情未齐时，签发返回 HTTP 200 和 `status: waiting`，无 `package`。重复实收同件返回原 `receipt_id`。有效听包与已实收件同号但内容不同，返回 HTTP 409，原件仍可按原号试听。未知录制号或实收号返回 HTTP 404。无效听者、拍窗、试听参数或听包返回 HTTP 400。普通返听件、节目和已存成片继续使用原接口。

## 试听口径

沿用普通个人返听的原拍前情和自声排除。先排除指定听者的棚端话筒，本拍本站插话计入本拍插话和。本拍和上一拍的每路剩余棚端插话及对应的本站插话，都参与原压低判断。任一路的绝对值达到 6 即压低，插话相抵也适用。讲解压低沿用向零取整，成声沿用 −10 至 10 的最终截幅。首录拍以前的棚端视为静音，该次请求给出的本站前情仍有效。

例如棚端第 7、8 拍的讲解均为 8，棚端插话均为 0。助播实收后关闭制作端并重开返听端，提交本地 `[−6, 0]` 和窗前 `0`，声音为 `[−2, 4]`。凭同一号再交本地 `[0, 0]` 和窗前 `0`，声音为 `[8, 8]`。若另收只含第 8 拍的听包，提交本地 `[0]` 和窗前 `−6`，第 8 拍为 `4`。

## 请求夹具

在项目根目录执行下列命令。`BaselineCheck` 走原普通返听接口，可以随冻结基线试跑。`FeatureCheck` 在新增接口可用后运行，使用独立的制作端和返听端进程及两份数据库。单独运行离线试听用例可查看实际用件和声音。断言失败会以非零退出。

```sh
python3 -B -m session.local_monitor_fixture BaselineCheck
python3 -B -m session.local_monitor_fixture FeatureCheck
python3 -B -m session.local_monitor_fixture FeatureCheck.test_offline_reopen
```
