# `notes/`：历史原始笔记、版本回执与桌面交付说明归档

这个目录保存的是项目开发过程中真实产生、未经改写的**原始资料整理版**（仅做了本机用户名脱敏 `C:\Users\...` → `<LOCAL_USER>`，部分原名含特殊字符的文件做了安全改名）。它作为**历史证据链**保留，方便你查“当时某个包为什么那样写、SHA256 是多少、车机回传了什么 JSON”。

> **阅读顺序提醒**：
> - 想要了解当前稳定版的正确架构与使用方式，请先读根目录 [`README.md`](../README.md) 和 [`docs/`](../docs/) 下的正式文档。
> - `notes/` 里的早期方案、参数、版本推荐**很多后来已被实车证伪或推翻**，不要因为某个旧 `.txt` 里写着“正式版/完美”就当现在还在用——请以 [`docs/version-history.md`](../docs/version-history.md) 的复盘结论为准。

## 子目录说明

| 子目录 | 内容 | 数量（入库时） |
|---|---|---|
| `root-notes/` | 项目根目录散落的版本台账与交叉核对笔记，包括：<br>• `VBF_version_ledger_before_VB.md`（UA–UF 详细版本规则与实测台账）<br>• `ux_v39_evidence_crosscheck.md`（UX/V39 证据核对）<br>• `readme_uz_v41_lukadev.txt`、`readme_va_v42.txt`–`readme_ve_v46.txt`（各版本当时的安装与改动说明原稿）<br>• `cross_upstream_grep.txt`、`ledger_pre_ul_um_sha.txt`、UU 构建输出日志等 | 17 份 |
| `desktop-guides/` | 桌面上各历史版本交付文件夹里的 `安装必看.txt`、`报告.md`、说明文档原稿（涵盖 UL/UM、UX/V39、UY/V40、UZ/V41、VA/V42–VE/V46、VF/V47、VG/V48 起自用/群友分流、WD/WE/WF/WG 各版等） | 29 组目录内文档 |
| `version-manifests/` | 每版构建/交付/打包时生成的 **JSON 回执与身份清单**（如 `uq_v32_delivery_result.json`、`uy_v40_result.json`、`vd_v45_result.json`、`we_v72_result.json`、`wf_v73_result.json` 等），记录精确字节数、SHA256、进程名与包路径 | 55 份 JSON |
| `ui-ver25-source/` | 早期 UI Ver25 版本的界面文本/源码备份（用于对照早期三指/自启面板演进） | 2 份 |

## 关于里面的外部链接与本地路径

- 文本里的 `<LOCAL_USER>\Desktop\...` 是开发时 Windows 桌面上的原始文件位置，仅作溯源记录，在你电脑上不存在，也不影响编译。
- 部分旧笔记里包含 `https://aka.doubaocdn.com/s/...` 分享链接——那是当时临时发安装包给车主用的第三方临时链接，**只作历史备查**（部分可能过期），正式安装包请一律从本仓库 GitHub Releases 下载。
