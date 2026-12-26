# 桌面支架 SolidCraft CAD 工程（2 层主立架 + 第 3 层方案 C）

由 OpenSCAD 参数化工程 `solidcraft-test` 转换而来的标准 **SolidCraft 原生参数化 B-Rep CAD 项目**，包含全部活跃打印件（`.sc`）与外部链接装配体（`.sc`），可在 SolidCraft 桌面端直接打开查看/编辑，也可通过 `solidcraft-cli` 一键重建、校验、导出 STEP/STL 并渲染快照。

> **范围**：`desk_stand` 2 层主立架（含桌面参考板、支架、横向底脚、十字支撑 v2）+ 第 3 层方案 C（纯 3D 打印齐平可堆叠版：三段式桁架深梁 + 4 块通用顶板 + 中柱盲塞）。不含旧 `shelf_*`、`desk_stand_tier3_a`、`ds_brace`（v1）、`ds_foot`、`ds_fit`。

## 目录结构

```
master/                  2 个全表达式驱动单文件 Top-Down 总装 (.sc)（零外链，改根参数整机自动重算！）
  desk_stand_master.sc          2 层立架 + 桌面（53 实体，17 个内部组件）
  desk_stand_tier3_c_master.sc  3 层方案 C + 桌面（77 实体，23 个内部组件）
parts/                   22 个原生参数化 B-Rep 零件文件 (.sc)（独立导出与打印用，含 print_face 与 appearance）
assemblies/              5 个外部链接装配体文件 (.sc)（component.insert_design，纯刚体变换）
scripts/
  params.py              单一尺寸来源参数表与派生几何（对齐原 OpenSCAD 工程）
  sc_builder.py          SolidCraft 命令脚本生成器（含表达式驱动草图/特征/刚体矩阵封装）
  build_parts.py         生成 parts/*.sc
  build_assemblies.py    生成 assemblies/*.sc
  build_master.py        生成 master/*.sc（全表达式驱动 Top-Down 单文件总装）
  verify.py              校验 parts/*.sc 与 assemblies/*.sc
  verify_master.py       校验 master/*.sc 默认态、干涉检查与 7 组多参数实时重建扫描
  export_print.py        导出 STEP (build/export/step/) 与按 BOM 命名的打印 STL (print/)
  render_snapshots.py    批量渲染多视角 PNG 快照与拼图 overview.png
tests/
  baseline_metrics.json  冻结的 OpenSCAD 实测包围盒、体积与 BOM 数量基准
docs/
  assembly_screws.md     紧固件规格与清单（2 层立架 + 第 3 层方案 C M5 补充）
  parts_catalog.md       零件清单、尺寸、体积与打印数量汇总
Makefile                 一键构建/校验/导出/出图入口
.gitattributes           配置 *.sc / *.json 走 solidcraft-cli textconv 文本化 diff
CLAUDE.md                SolidCraft CAD 工程开发与 Agent 协作约定
```

## 桌面端整体编辑（推荐）

直接用 SolidCraft 桌面端打开 [master/desk_stand_tier3_c_master.sc](master/desk_stand_tier3_c_master.sc)（或 2 层版 [master/desk_stand_master.sc](master/desk_stand_master.sc)）：
- 在 **Parameters → Favorites** 修改任意根参数，全部组件几何与实例位置实时联动重算（零外链依赖）：
  - `bay_w`（默认 `230 mm`，推荐 `200~300 mm`）：格内净宽，同步驱动层板、固定梁、十字支撑、横向底脚、桁架深梁与顶板
  - `panel_w`（默认 `290 mm`，推荐 `240~320 mm`）：侧框与单块层板进深，同步驱动全部进深方向组件与定位
  - `body_h`（默认 `258.91 mm`，推荐 `220~300 mm`）：1–2 层侧框高度，插孔数自动按公式增减
  - `tier3_h`（默认 `258.91 mm`，推荐 `155~300 mm`）：第 3 层侧框高度（如改 `207.13 mm` 自动变为 4 孔）
  - `thick`、`base_h`、`board_t`、`deck_t`、`tile_deck_t`、`tile_rib_h`、`beam_mid_h`、`desk_w`、`desk_l`、`desk_t`
- 在左侧 Browser 中 **Activate** 任意组件即可在完整装配上下文里就地编辑，多实例自动同步。

## 常用命令

```bash
make textconv-setup   # 配置本地 git diff textconv（首次执行一次）
make all              # 重建全部零件 + 外链装配体 + 单文件 Top-Down 总装 + 全量校验
make master           # 仅重建 2 个全表达式驱动单文件总装
make check-master     # 校验 master/*.sc 默认态、干涉与 7 组多参数实时扫描
make parts            # 仅重建 22 个原生参数化零件
make assemblies       # 仅重建 5 个链接装配体
make check            # 运行 scripts/verify.py 并生成 build/report.json
make export           # 导出全部零件 STEP 到 build/export/step/
make print            # 导出带 BOM 数量的打印 STL 到 print/desk_stand/ 和 print/tier3_c/
make snapshots        # 渲染全部零件/装配体 PNG 快照与拼图
make clean            # 删除 build/ 与 print/ 产物
```

## 环境依赖

| 依赖 | 必需 | 说明 |
|---|---|---|
| `solidcraft-cli` | 是 | `/opt/homebrew/bin/solidcraft-cli`（已验证版本 `0.73.0`） |
| Python 3 | 是 | 仅使用标准库 |
| ImageMagick (`montage`) | 否 | 用于拼装 `parts_overview.png` / `assemblies_overview.png` |

## 校验说明

`make check` 会对全部 22 个零件与 5 个装配体执行严格校验：
- 零件封闭性（单一流形封闭体 `closed == true`）
- 包围盒精度（容差 `±0.05 mm`）
- 体积对比 OpenSCAD 基准（容差 `±0.5%`）
- 拓竹 H3C 打印床（`330 × 320 × 325 mm`）适配与贴床（`z_min = 0`）
- 打印贴床面（`body.print_faces` 全部 `all_set == true`）
- 代表性零件 `--param` 参数化重建回归测试
- 装配体 `inspect.interference` 干涉审计

> 注：装配体使用 `component.insert_design` 纯刚体变换（`det = +1`）。原 OpenSCAD 中最右列侧框 / 底座使用沿 X 镜像（`det = -1`），此处改为等价的刚体旋转，所有立柱、插销、插槽、螺孔与外侧沉头位置完全精确重合。
