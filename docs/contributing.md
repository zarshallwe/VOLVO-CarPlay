# 贡献指南：怎么改才不“夹带私货”、不把车机改坏

本项目之前最大的内耗，来自“看似在修一个小问题，顺手改了一堆别处，结果老的又坏了”。这份指南是给所有后续贡献者（包括人类开发者和 AI 助手）的硬约束。

## 1. 三条不可违背的总原则

1. **先抄跑通的，再谈自己写**
   - 借鉴上游或第三方方案前，必须**对照源码原文**确认它的完整调用链，不能凭记忆或“听说”只搬一个参数、一个字节或一个状态位。
   - 把“抄了哪一层、漏了哪一层、上游跑在哪个架构层、我们跑在哪个架构层”写进 PR/提交说明。方向盘按键的多次失败（见 `steering-media-keys.md`）就是因为只抄了 U10 的 `03` 字节，漏了它的 `/info` 注册和 socket 通道。
2. **离线验证通过 ≠ 实车修复完成**
   - Unicorn 模拟器跑通、C++ 主机测试通过、VBF 解包一致，只证明“代码逻辑在模型里成立”。
   - 任何未装车验证的包，文档、Release 说明和 commit message 里**必须**明确标注 `real_car_verified=false`（未实车验证），严禁写成“完美修复”“彻底解决”。
3. **实车出现回归，先回退机制，不叠加补丁**
   - 新版上车出现卡死、重启、黑屏或功能失灵，而旧基线稳定：第一动作是**撤回引发回归的机制回到已知稳定基线**，不要在坏机制上继续叠状态机、延时器或开关试图掩盖。

## 2. 改动禁区（未经车主/维护者明确要求绝不动）

| 禁区 | 位置 | 原因 |
|---|---|---|
| **物理 Home 锁存与防拉回状态机** | `app/shell.cpp` 的 `homeLeft`、`fullTries`、`applyLayout()`、`onDid()`、`onBeat()` | 实车反复打磨才稳定住“按 Home 不拉回”，历史上多次因改按键或自启顺手改坏 |
| **已实车通过的 V62 缩放与卡片几何** | `core/map.c`、`core/display.c` 的 `960×720`、`210×158mm`（WH 为 `165×124mm`）、`fps=30`、`SAFE_X/Y/W/H = 258/54/444/570`（WH 为 `252/54/456/560`）与 `row_of_960` | 缩放与卡片定位在 WH/V75 实车确认；V84 的 safeArea/物理尺寸微调与 `/info initialURL` 进入 V89 基线（离线验证，实车观感待实测） |
| **受保护的原生视图链** | `inside.c` 的 Thumb 指针约定、thunk 结构、`sum_32`/`0xA1630` 校验 | 写错 Thumb bit 或跳过 FNV 校验会导致车机直接重启或 HardFault |
| **群友版品牌边界** | `app/app.conf`、`app/qml/main.qml`、`app/icon.png`、`app/qml/vocao_logo.png` | 群友开源版必须保持 `VoCao Carplay`、JL 图标、VoCao 铁标、无沃尔沃车标 |

## 3. 版本号与分支纪律

1. **版本号递增不跳号，且四处同步**：
   - 开发新后缀（当前仓库默认 `XL/V90`，下一版例如 `XM/V91`，须先确认车上已装字母之上且未被其它脚本/工具占用）时一律通过脚本修改：
     ```powershell
     python tools/build_group.py --suffix XM --num 91
     ```
   - 它会同步 `app.conf` 的 `Version`、`VersionName`、`PartNumber`、`ViewProcess` 和 QML 的 `appVersion`、`verText.text`。
   - **绝不在装车包里重用一个车上已经装过的 `sw_version` 字母后缀**（车机会静默跳过安装，导致你以为“新代码没效果”，其实刷的根本没生效——这是最常见乌龙之一）。
2. **`main` 分支只放已验证的稳定基线**（当前为 V89 核心 / 群友 `XL/V90`；V89 的按键修复目前是离线 25 项通过、`real_car_verified=false`，发布记录已如实标注）。
   - 未装车验证的实验代码放独立功能分支（如 `experiment/xxx`）或推上 PR，不要直接污染 `main`。
   - 历史实验源码快照统一归到孤儿分支 `archive/versions`（只供查历史源码和复盘，不建议普通车主直接刷里面的实验版）。

## 4. 提交前必须跑的检查

在本地（Windows 或 Linux/macOS 均可）执行：

```powershell
# 1. 仓库静态红线检查（品牌、版本一致性、无本机用户名、无原厂二进制）
python tools/verify_repo.py

# 2. 完整群友构建与 VBF 解包逐字节校验
python tools/build_group.py

# 3. 页面 QML 仿真测试（若改动了 QML 或 shell.cpp）
# Windows 上如遇字体目录 warning，加环境变量 QT_QPA_FONTDIR=C:\Windows\Fonts
python tests/test_page.py
```

- 如果你修改了 `core/*.c`（`into.c`/`inside.c`/`map.c`/`display.c`/`carplay.c` 等），还应运行与核心相关的 Unicorn 仿真测试（在 `example/` 环境：`python tests/test_a9.py`、`python tests/test_h264.py` 等），并如实把结果贴进 PR 描述（**包括没过的测试项**）。
- 已知上游测试与本分支 45fps / IHU 3.0 `map=0` 声明的差异项（`test_speed.py`、`test_graph30.py`、`test_unit.py`）在 CI 中标为 `continue-on-error: true`（advisory）——你可以看到它们的日志，但**不要靠 `--accept` 覆盖 `speed.json` 或放宽断言来“刷绿”**，除非你明确修改了对应功能并有充分理由同步更新基线（并在 PR 说明理由）。

## 5. PR / Issue 描述模板建议

```markdown
### 改了什么（精确到文件与函数）
### 抄自哪个上游/方案？抄全了哪几层，是否省略了什么？（附上游 URL + commit/revision）
### 没改什么（确认未触碰 shell.cpp Home 状态机与 V62 几何）
### 版本后缀（当前包后缀与上一个后缀，确认未与车上已装重复）
### 验证证据
- [ ] `tools/verify_repo.py` 通过
- [ ] `tools/build_group.py` 构建与 VBF 逐字节解包比对通过
- [ ] 页面/仿真测试通过（贴出命令与退出码）
### 实车验证结果
- real_car_verified: true / false
- 若是 true：车型、IHU 版本、iPhone 型号与 iOS 版本、高德 App 版本、测试了多少次（含失败次数）
```

## 6. 仓库文档与笔记归档规范

- `docs/`：经过源码核对的正式说明文档（读代码时发现文档与源码不符，优先改文档对齐源码事实）。
- `notes/`：历史版本台账、桌面安装说明原稿、JSON 回执与早期路线交叉核对记录（只读归档，里面的早期链接/参数可能已过时，正文以 `docs/` 为准）。
- `research/`：逆向与协议分析脚本、Lysview/DiPO 对照笔记、Unicorn 主机测试台源码、标定脚本。**只放文本/脚本/文档，不放原厂 `.exe`/`.dll` 或大型构建产物**。
- `history/`：早期开发过程中的临时备份源码、历史调试测试脚本（如 `test_v*.py`），保留用于考古，不进 `main` 的默认测试运行路径。
