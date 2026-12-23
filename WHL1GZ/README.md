# 走行时间脚本

两个 Python 脚本，用来补全线路服务文件，并把新的运行时间写进已有的走行文件。只依赖 Python 标准库，可在 Git Bash 中运行。

## 环境

Python 3。确认版本：

```bash
python --version
```

若提示找不到 `python`，改用 `python3` 或 `py -3`。

## 文件

| 文件 | 作用 |
| --- | --- |
| `add_areas.py` | 根据服务文件和停车区域，生成带起止区域的服务文件，并生成走行文件 |
| `merge_movements.py` | 走行 id、起点、终点都一致时，把新文件里对得上的 `time` 直接写回老文件 |
| `WHL1GZ_Services.xml` | 线路服务，包含各条 `elementaryPath` |
| `stoppingAreas.xml` | 停车区域，用来把站台、库线、边界引用换成停车点 |

`001`、`01` 和 `1` 按同一个编号处理。

## add_areas.py

读取 `WHL1GZ_Services.xml` 和同目录下的 `stoppingAreas.xml`。不带参数时，服务文件取脚本所在目录。这两个原文件都不会被修改。

每条 `elementaryPath` 的起点、终点分别查找：

- `startStablingRef`、`stopStablingRef` 对应 `stoppingAreas.xml` 里的 `stablingRef`
- `startPlatformRef`、`stopPlatformRef` 对应 `platformRef`
- `startBoundaryRef`、`stopBoundaryRef` 对应 `boundaryRef`

找到所在的 `stoppingArea` 后，写入该区域里的 `stoppingPointRef`。只有一个停车点时用它；有多个时，用与该 `stoppingArea` 的 `id` 相同的那个。

脚本和这两份 XML 放在同一目录时：

```bash
python add_areas.py
```

也可以指定服务文件。`stoppingAreas.xml` 必须和这份服务文件在同一目录：

```bash
python add_areas.py /d/path/WHL1GZ_Services.xml
```

第二个参数可以指定服务文件的输出路径：

```bash
python add_areas.py /d/path/WHL1GZ_Services.xml /d/path/WHL1GZ_Services_new.xml
```

默认输出写在服务文件旁边：

- `WHL1GZ_Services_new.xml`：在每条路径的终点引用下面插入 `predefinedStartArea` 和 `predefinedStopArea`
- `movementElements.whl1.xml`：每条路径一条走行，`id` 与路径相同。每条走行连续写出 `runningTime` id `0` 到 `4`，`time` 都是 `100`，编组引用固定为 `1`

路径里已经有 `predefinedStartArea` 或 `predefinedStopArea` 时，这条路径保持原样。没有终点引用的路径不插入这两行。同一目录里如果已有 `movementElements.whl1.xml`，这次运行会覆盖它。

终端里 `paths filled` 是起止停车点都填上的条数，`paths left blank` 是至少一侧留空的条数。`check:` 下面是没对上的引用。

## merge_movements.py

第一个参数是老文件，第二个参数是新文件。老文件是完整底稿，新文件可以只有部分走行、部分 `runningTime`。`add_areas.py` 生成的连续 `runningTime` 开头标签也可以读取。

```bash
python merge_movements.py movementElements.whl1 movementElements.shl34
```

脚本直接改老文件，只改 `time`。必须同时满足：走行 `id` 一致，`predefinedStartArea` 一致，`predefinedStopArea` 一致。

- 上述三项都一致，且同一个走行里 `runningTime` 的 `id` 两边都有，就把新文件的 `time` 写入对应条目
- 新文件只有 `0、1、2、3`、没有 `4` 时，`0` 到 `3` 仍会更新，`4` 保留老文件的 `time`，并写入日志
- 新文件有、老文件没有的 `runningTime` id，不写入老文件，并写入日志
- 新文件有、老文件没有的走行，不加入老文件，日志开头重点提醒
- 走行 `id` 一致，但起点或终点与老文件不同时，不修改 `time`，并在日志最前面重点提醒，由人工处理
- 编组引用不同时，`time` 仍会更新，差异写在该走行的日志里
- 只有老文件有的走行原样保留

新文件不会被修改。默认在老文件同一目录写出：

- `movementElements.merge.log`：中文日志，用能显示中文的编辑器打开

参考条数默认是 `5`，表示新文件应有 `runningTime` id `0、1、2、3、4`。不够只提醒，不中断。改成 `3`：

```bash
python merge_movements.py --expect 3 movementElements.whl1 movementElements.shl34
```

也可以指定日志路径。`--log` 不能与两个输入文件同名。

```bash
python merge_movements.py movementElements.whl1 movementElements.shl34 --log result.log
```

终端提示是英文。`movements updated` 是 `time` 发生变化的走行条数，`area mismatches` 是走行 `id` 一致但起点或终点不一致、因此未改 `time` 的条数，`movements missing from old` 是新文件有而老文件没有的走行条数。
