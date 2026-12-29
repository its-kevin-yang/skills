# XIAO 模组 3D 建模入门

给 Codex 一个商品页或 Wiki 链接就能开始。它会先找对应型号的公开 KiCad 板档，再告诉你哪些尺寸可以确认、哪些需要补图。第一次使用请先完成下面的安装。已安装的用户可以直接复制这段话，把链接换成自己的产品。

> $xiao-3d-model-creator 请为 https://wiki.seeedstudio.com/xiao-ch32x035-getting-started/ 建立 3D 模型。请从官方资料下载匹配版本的 KiCad 工程，检查本机环境和附件。先列出已确认的尺寸、缺件及替代方案。找不到原厂 STEP 时可到立创商城寻找相似件，注明差异。完成后交付一份高精度 STEP 和一张 45° 斜视 PNG。

## 1. 第一次安装

准备能访问本仓库的 Codex 和一个可写的工作文件夹。可以直接向 Codex 发送下面的安装请求。私有仓库需先在本机登录有权限的 GitHub 账号。

> 请安装 https://github.com/its-kevin-yang/skills/tree/main/xiao-3d-model-creator 到本地。检查 Python 和 KiCad，在独立虚拟环境中安装建模依赖，运行 project.py doctor，并告诉我哪些缺项会影响本次建模。

也可以手动下载仓库，把完整的 xiao-3d-model-creator 文件夹放到用户目录下的 .codex/skills/。如果设置了 CODEX_HOME，就放到该目录下的 skills/。确认技能目录内直接包含 SKILL.md、scripts、references、assets 和 agents。已有同名目录时先备份本地修改。安装后新开会话，输入 `$xiao-3d-model-creator` 调用。

| 软件 | 什么时候需要 |
| --- | --- |
| [Python](https://www.python.org/downloads/) | 本地构建必需。推荐 64 位 Python 3.13，使用独立虚拟环境 |
| [建模依赖清单](references/requirements.txt) | 必需。NumPy、Pillow 负责预览，Gerbonara 和 Shapely 解析板层与轮廓，cadquery-ocp-novtk 负责实体和 STEP |
| [KiCad](https://www.kicad.org/download/) | 从 .kicad_pcb 导出制造文件时需要。选择能打开该工程的版本，安装对应 3D 模型库。已有完整 Gerber、钻孔和贴装表时可跳过导出 |
| FreeCAD | 推荐用于独立打开 STEP、量尺寸和检查装配 |
| 表格与图纸工具 | 按输入选装。openpyxl 读 XLSX，xlrd 读旧 XLS，PyMuPDF 读 PDF。CSV 和已有 STEP 不需要这些包 |

**手动检查环境**。以下命令任选一组，默认技能已安装。若 Codex 代办，请让它在后续命令中持续使用同一个 Python 解释器。

Windows PowerShell。先确认 python --version 显示 3.13.x。若指向其他版本，请用 Python 3.13 的完整路径创建环境，例如 `& "$env:LOCALAPPDATA/Programs/Python/Python313/python.exe" -m venv $V`。

```powershell
$HomeDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { "$HOME/.codex" }
$S = "$HomeDir/skills/xiao-3d-model-creator"
$V = "$HOME/.venvs/xiao-cad"
python --version
python -m venv $V
$P = "$V/Scripts/python.exe"
& $P -m pip install -r "$S/references/requirements.txt"
& $P "$S/scripts/project.py" doctor
& $P -c "import OCP, gerbonara, shapely, numpy, PIL; print('CAD OK')"
```

macOS 或 Linux

```sh
S="${CODEX_HOME:-$HOME/.codex}/skills/xiao-3d-model-creator"
python3.13 -m venv "$HOME/.venvs/xiao-cad"
P="$HOME/.venvs/xiao-cad/bin/python"
"$P" -m pip install -r "$S/references/requirements.txt"
"$P" "$S/scripts/project.py" doctor
"$P" -c "import OCP, gerbonara, shapely, numpy, PIL; print('CAD OK')"
```

看到 CAD OK 后，检查需要使用的 KiCad 命令。Windows 上如果 doctor 找不到 kicad-cli，可用 `& "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" version` 检查，版本目录按实际安装位置修改。仅建模时可以忽略 Blender、FFmpeg、imageio-ffmpeg、moderngl 缺失提示。若 pip 找不到 OCP 安装包，先核对解释器版本、CPU 架构和包源，再切换到有匹配安装包的环境。

## 2. 整理输入资料

可以直接上传附件，也可以给出工作文件夹路径。先说明产品型号、硬件版本和实际装配选项，例如是否带排针。**同一修订、同一料号的资料越完整，越容易把位置、高度和外观做准。** 若只能补一类资料，优先补影响装配的尺寸。

| 提供什么 | 能确认什么 | 缺少时怎么办 |
| --- | --- | --- |
| 商品链接、官方 Wiki 或 .kicad_pcb | 板型、版本、板框、孔位和器件坐标 | 有链接时由 Codex 查官方资源。也可给 Gerber、Excellon 钻孔和贴装 CSV |
| BOM、贴装表、正反面与侧面实拍 | 实际料号、位号、方向、哪些器件不贴装 | 标明样机与量产差异。只有原理图无法确定机械位置 |
| USB 连接器 STEP 或机械图 | 接口外伸、插口中心高度、固定脚与槽孔 | 优先补接口侧视图和安装基准，涉及开壳时需实测 |
| 按键、指示灯、RGB LED 的 STEP 或尺寸图 | 按帽高度、中心位置、发光面、透镜和极性 | 提供封装和实物近照，标明按钮未按下时的高度 |
| 屏蔽盖 STEP、2D 图纸或承认书 | 壁厚、折边、定位脚、板面到盖顶高度 | 测 PCB 上表面到盖顶，注明总高是否含伸入 PCB 的脚 |
| 标签矢量 PDF、SVG 或带尺寸的清晰图 | 裁切尺寸、圆角、印刷图案、贴放方向 | 实拍配合长宽可近似还原。另注明贴纸厚度、是否含胶 |
| 卡尺实测、母板封装或外壳图 | 板厚、装配原点、按钮与外壳间隙 | 说明测量起点、终点和单位，避免把整机厚度当成 PCB 厚度 |

例：把 `USB1_厂家_料号.step`、`K1_K2_料号.step`、`Shield1_尺寸图.pdf` 与 BOM 放在一起。2D 图纸即使没有 STEP 也有用。照片尽量垂直拍摄，附比例尺，拍清板边和背面焊盘。只提供照片时可以做外观近似，不能据此确认焊盘或开壳尺寸。

## 3. 让 Codex 找板档和缺失器件

1. 从商品页找到对应型号的官方 Wiki，查看 Resources、Hardware Design 或 PCB Design Files。下载公开的 KiCad 工程，解压后检查 .kicad_pcb、修订号和板型，保留来源网址。以 [CH32X035 官方 Wiki](https://wiki.seeedstudio.com/xiao-ch32x035-getting-started/) 为例，可在 Resources 中找到 KiCad Project。
2. 找不到匹配版本、链接失效或需要权限时，Codex 应说明具体缺项。可改传官方 ZIP、PCB 源文件或工厂 Gerber 包。不要拿 Plus、Sense 或旧修订直接代替。自动查找由联网的 Codex 完成，离线 Python 脚本只处理本地文件。
3. 按 BOM 核对 PCB 关联的模型、你提供的同料号文件和原厂资料。缺件时先在[立创商城](https://www.szlcsc.com/)搜索完整厂家料号，例如 `CQ-TB1ZP21`。没有结果再搜封装和关键尺寸，例如 `轻触开关 3×2.5 顶按 1.5mm`。查看有无可用的 3D 文件或尺寸图，遵守素材许可。
4. 替代件逐项比对焊端间距、定位脚、安装面、主体外形、总高、操作或插拔方向。例如 USB-C 还要区分沉板和板上安装。记录原料号、候选料号、来源、差异和用途。若尺寸不匹配，按原件 2D 图重建简化件。影响配合的未知尺寸先请用户确认。

## 4. 核对参数并生成模型

Codex 会在工作目录中建立 `<产品名>_3D`。原件放在 01-User_Input，分版本的板档导出物放在 02-PCB_Gerber，配置、脚本和检查记录放在 00-Source，成品放在 03-Output。

- **确认基准**。核对板厚、板框、孔型、正反面、D0 或引脚 1、USB 朝向、装配原点和阻焊颜色。XIAO 系列默认 PCB 厚 1.2 mm。若资料冲突请列明差异。其他模组按本板资料确定。
- **确认装配**。让 Codex 给出一份按位号整理的清单，区分原厂模型、按图重建、相似件和未确认项。标明 DNP（不贴装）和背面器件。确认后再生成装配。
- **构建并回读**。从同一版 PCB 导出双面铜、阻焊、丝印、板框、钻孔和贴装坐标。核对开窗与铜层交集、半孔和槽孔后生成板体，装入器件、屏蔽盖、标签与印刷实体。重新读取 STEP，验证几何并渲染预览。

可以这样回复确认请求：

> 已确认使用 V1.00，PCB 厚 1.2 mm，原点取板底中心，USB 朝 +Y，不装排针。按键使用附件中的原厂 STEP。允许对遮挡的阻容件按封装近似，涉及外壳开孔的尺寸请标出未确认项。

需要手动复现时，先看[项目初始化](references/handoff.md)，再按 [CAD 执行指南](references/cad.md) 运行 inspect_board.py、layers.py 和 build.py。inspect_board.py 生成的是待填写的 board.json 模板。需要按本板填写参数，并根据 BOM 另建 assembly.json。省略装配配置只会得到板体。旧项目保留的脚本副本不会自动升级，重新构建时请指定新版技能脚本。

## 5. 打开成品并验收

以 XIAO CH32X035 为例，03-Output 当前只放两件成品。

| 文件 | 检查方法 |
| --- | --- |
| XIAO_CH32X035_3D.step | 唯一高精度模型。用 FreeCAD 打开并量取板长、板宽、板厚、USB 外伸及按帽高度。绑定 EDA 封装时核对原点、焊盘和引脚 1 |
| XIAO_CH32X035_3D.png | 2560 × 2048 灰底正交图，从正面顺时针转 45° 再向后倾 45°。检查接口、文字、灯芯与器件方向 |

要求交付时注明尺寸单位、绑定原点、朝向、验证结果和仍需实测的项目。数字回读只能验证模型与输入是否一致，开模或生产前仍需用实物确认配合。

**后续修订**可以直接说“用附件替换 K1 和 K2，其他器件保持不变，重新生成 STEP 和 PNG”。成功后上轮成品自动归档到 03-Output/v1、v2 等目录。若只看到板体，先检查 assembly.json 和贴装位号。若焊盘错位，先核对文件版本、毫米单位、坐标原点和背面翻转设置。
