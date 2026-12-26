# CLAUDE.md

This file provides guidance for working with this **SolidCraft native parametric CAD** project.

## 核心约定

本项目是标准的 **SolidCraft 原生参数化 B-Rep CAD 工程**（`.sc` 文件 + Python 生成脚本 + `solidcraft-cli` 自动化验证），同时提供两套互补形态：
- **单文件 Top-Down 总装（桌面端整体编辑首选）**：`master/desk_stand_master.sc` 与 `master/desk_stand_tier3_c_master.sc`（由 `scripts/build_master.py` 生成）。全部内部组件的特征几何与实例位姿均直接引用根级 Parameters 表达式，零外链依赖，改一个参数整机实时重算。
- **分件工程（打印导出与外链装配）**：`parts/*.sc` + `assemblies/*.sc`（由 `scripts/build_parts.py` 与 `scripts/build_assemblies.py` 生成），统一从 `scripts/params.py` 派生。
- **单一尺寸来源**：所有驱动尺寸与派生算式集中在 `scripts/params.py`，严禁在特征步骤里散落魔法数字。
- **原生特征时间线**：零件与内部组件均使用用户参数、草图与原生 B-Rep 特征（拉伸、倒角锥、布尔、孔/六角孔、矩形阵列、外观）构建。
- **布尔卫生**：所有切削体入口/出口外伸 `1 mm`，融合特征重叠 `0.01 mm` 以上，避免 `Boolean retry` 与共面薄片。
- **六角孔朝向映射**：OpenSCAD `hexagon(f, ang)` 转 SolidCraft `sketch.polygon.circumscribed` 时，`"YZ"` 平面取 `ang % 60`，`"XY"` / `"XZ"` 平面取 `(ang + 30) % 60`。

## 修改后必做验证

1. 改了参数或零件建模后：运行 `make all`（或分别运行 `make parts assemblies check` 与 `make master check-master`）。
2. 检查 `build/report.json` 与 `build/master_report.json`，确保全部零件、装配体、主总装及多参数扫描均为 `PASS`。
3. 改了可见几何后：运行 `make snapshots` 并检查渲染图，确认形状与配合关系。
4. 仅在明确确认设计有意变化时才更新 `tests/baseline_metrics.json`。

## 常用命令

```bash
solidcraft-cli eval parts/ds_base.sc                                # 检查单个零件体积与包围盒
solidcraft-cli textconv parts/ds_base_seam.sc                       # 查看适合 git diff 的文本表示
solidcraft-cli snapshot assemblies/desk_stand_tier3_c.sc --out /tmp/t3.png --view iso --no-grid
solidcraft-cli run --in parts/ds_board.sc --out /tmp/board.step     # 导出单件 STEP
```

## Git 配置

已通过 `.gitattributes` 配置 `*.sc` 与 `*.json` 使用 `diff=solidcraft`；本地启用命令：
```bash
make textconv-setup
```
`build/`、`print/`、`*.bak` 已在 `.gitignore` 中忽略，不要提交构建产物。
