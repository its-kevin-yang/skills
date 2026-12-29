# CAD 执行指南

先按 [运行环境](handoff.md) 设置变量。命令使用全新目录。固定原件，单独记录 revision、批准范围、来源和配置变更。自动工具覆盖常见 KiCad Gerber 和显式装配，特殊格式逐板扩展。纯照片只能作为外观近似。

## 读板

1. 对 KiCad 源优先在副本中用同版本 kicad-cli。先查 pcb export gerbers、drill、pos --help，导出 F.Cu、B.Cu、F.Mask、B.Mask、F.Silkscreen、B.Silkscreen、Edge.Cuts、Excellon 及双面元件 CSV。采用同一原点、毫米、非 Protel 扩展、绝对坐标，关闭背面翻转。保留 .gbrjob。按 PCB 和实物 BOM 确定 DNP、子板和实际贴装选项。只有厂家 Gerber 时注明来源，缺的层按情况索取。
2. G 指向这块板独立的 Gerber 目录，POS 是列名 Ref,Val,Package,PosX,PosY,Rot,Side 的 KiCad CSV。无坐标时两条命令均去掉 --pos 参数。

    "$P" "$S/scripts/inspect_board.py" "$G" "$D/profile" --pos "$POS"

3. 打开 inventory.json，核对层名、钻刀、元件、job 与板框。确认板子不含拼板、开链、负片反相等未处理情况。填本次 board.json，禁止套案例。origin_mm 是绝对 Gerber 坐标中选定的绑定原点；先减原点再按 rotation_deg 逆时针旋转。建议板框中心或实际母板封装原点，避开含接口的包围盒。以引脚 1 和另一侧非对称触点核对。厚度和表面层用 mm，thickness 含两面接触层，skin 是每面等效外层，plate 孔壁厚，ink 丝印厚。约束为 0 < ink < skin < thickness/2。colors 使用 6 位无 # sRGB。若两面颜色、开窗结构或厚度不同，在项目副本中按各面独立建模，不能平均掉差异。
4. layers 指定文件名或唯一模式。drills 逐文件列 file、plated 布尔值；KiCad 同档混合孔启用 kicad_mixed，要求每个 T 号有明确 AperFunction 和可对应的绝对坐标记录。每个钻孔文件默认 omit_vias=true，按刀号匹配 Plated,PTH,ViaDrill，仅跳过孔壁也在板内的圆孔，记录跳过数量。检查两面丝印、焊盘及功能孔。需保留过孔时设 omit_vias=false。未标注用途的孔默认保留，混合镀层无法解析时停止核查。ignore_mm 是独立的强制直径过滤，默认留空，旧配置应先清除可能误删同径功能孔的条目。check_mm 仅列需要以圆弧数值复核的镀孔直径，槽孔靠轮廓复核。没有钻孔才用空列表。确认无丝印可将 F_Silkscreen 或 B_Silkscreen 加入 absent。定制文件名、单位不明、盲埋孔、背面装件、板内开槽、软硬结合、阶梯板和单面铜应先核对或扩展解析，再交付。不得假造另一面。expected 按独立证据可填 outline_mm、checked_holes、F、B 的期望值。

    "$P" "$S/scripts/layers.py" "$G" "$D/profile/board.json" "$D/layers" --pos "$POS"

检查 F.png、B.png 和原图，B 从板下看。程序提取板边中心线、孔壁、真实铜与阻焊开窗的交集。以 Gerber 查看器核查极性、开窗退让、边缘半孔、内部切口和贴装方向。发现不符先查坐标、图层和钻孔，禁止移动单个焊盘去迁就模型。

### 阻焊表现

board.json 顶层 separate_mask 默认 false。正反阻焊 Gerber 仍参与焊盘和丝印计算。FR4 整体使用 mask 色，板边同色。用 ink 作为每面等效焊盘厚度，基材和孔壁从 ink 到 thickness − ink，背面丝印厚 ink，正面丝印厚 2 × ink，保持外表面和接触基准。它是外观模型，不能据此测量工艺层厚。需独立阻焊或区分板边时设 separate_mask=true，使用 skin 及原分层路径。切换模式后重新生成 geometry.json 再构建模型，复核时使用对应配置。旧项目脚本副本不会自动更新。

## 匹配 PCB 关联模型

按同一修订的 PCB、pos.csv 和 BOM 准备 assembly.json。用 --pcb 指定板档，必要时用 --library 指向本机 KiCad 的 3dmodels 根目录。优先核实封装链接、料号、安装面、尺寸、方向、模型偏移和实际高度。不同数值的阻容可以共用同一外形，封装相同却高度、极性或材质不同的器件要分开。版本变量映射到本机库时，核对实际模型。仅使用可信的本地文件，避免执行工程附带脚本。

    {"parts":[
      {"ref":"R1","name":"R1","modes":["hq"],"require_link":true},
      {"ref":"R2","name":"R2","modes":["hq"],"require_link":true}
    ]}

- 仅装配清单中明确列出的已贴装位号。排除 DNP、测试点和虚拟件。每个版本每个位号一条记录时自动优先查 PCB 链接，linked=true 可显式指定，require_link=true 表示缺少对应模型就报错。多条组合件先核对能否以单个库件替代。若链接不适用，用 linked=false 保留已审核替代结构。size、step 等作为找不到链接时的备选。实例以贴装文件和 PCB 坐标为准，不叠加备选结构的变换。
- 支持顶面、单位缩放、零模型局部旋转的单一可见 STEP，保留贴装旋转及局部毫米偏移。WRL 只检查同名 STEP。背面、多个模型、非单位缩放或模型局部旋转需核实并扩展变换或准备校正后的替代件。检查 Fallback 日志，提示哪些位号未采用链接及原因。
- 关联模型以文件内容哈希共享 XCAF 定义，位号保存在装配实例，按面保留源颜色。回读校验位号、颜色集合和各自的包围盒。渲染工作区按位号拆分，不能按模型名把所有电阻合并。对照至少两颗同型件和不同方向的端头。不要用体积节省比例替代校验。

## 装配及复用

assembly.json 含 parts 列表。每项使用独立名称。ref 提取 pos 位置和旋转，显式 xyz 或 rotation_xyz 覆盖。相对 STEP 路径以 assembly.json 为基准，器件局部原点应是安装面和封装锚点；先绕固定 XYZ 轴旋转（度），再平移。底面件需显式填写三轴旋转和位置。导入后核对键位、引脚、接地片和最大高度。以下仅说明输入语法，按真实器件重建数值。

    {"parts":[
      {"name":"J_MAIN","ref":"J_MAIN","step":"parts/connector.step","rotation_xyz":[0,0,90]},
      {"name":"R_A","ref":"R_A","size":[1,0.5,0.35],"color":"292929"},
      {"name":"metal frame","xyz":[0,0,1],"size":[9,8,1],"radius":0.3,"wall":0.15,"color":"BDC0C5"}
    ]}

size 长宽高以局部 XY 中心、Z 底面定位。可选 radius 圆角、wall 开口框壁厚。contours 替代 size 时传 [多边形…]，每个多边形为 [外环,内环…]，每环为 [[x,y],…]，另给 height。适合贴纸图案和丝印。SVG 展开 transform 和字形后按物理尺寸转轮廓，保留镂空。非平面折边、焊脚、圆盖等用对应 STEP 或扩展 OCP 实体，并核验干涉。空 parts 只能称裸板。

- 核准的器件可在项目的 00-Source/components 或用户指定共享库登记。metadata.json 填 maker、mpn、revision、size_mm、origin、source、license。保留证据、授权范围与实物版本，不擅自发布。
- project.py register LIB PART.step metadata.json 按厂家、料号、版本建立记录，check LIB 验证文件哈希。选定的同名实体可由 component.py SOURCE.step selection.json PART.step 提取；selection 必填 source_sha256、exact_names、count、origin_mm。同名路径可将 exact_names 换成 exact_ids，沿用扫描的 split_solids。只做平移，检查朝向。复用时匹配料号版本，或全面比对外形、焊脚、孔位、朝向和配合尺寸，无法确定请标记并询问。先核查板档链接，缺失或不符时优先原厂替代件。

## 高精度装配细节

只构建 hq。assembly.json 中未指定 modes 或包含 hq 的项会进入装配。迁移旧配置时核对仅标 eda 或 standard 的部件，确保必需位号和印刷均有高精度几何。移除旧版 inlays，改用透明透镜与独立灯芯。

- HQ 保留可见光学层和真实内部件。alpha 表示不透明度，范围 0 到 1。HQ 可读入带透明度的器件 STEP。按实拍和结构图分开透镜、芯片、触点，检查拆开后形状和位置。按部件命名并细化外形，避免把整板合并成一个实体。按面着色的复杂库件需核对回读，必要时按颜色分件。
- 保留文字内孔、独立点和凹轮廓，不使用 FACETED_BREP 或扇形填充。按实物确认后再建内部近似件。未掌握内部结构时，HQ 优先细化有证据的外观、材质和可拆件，说明哪些镜头不适用。

以下示范灯窗，单位 mm，尺寸、颜色、数量和坐标需按本板重新确定。

    {"parts":[
      {"name":"Indicator die","modes":["hq"],"xyz":[0,0,1.6],"size":[0.3,0.2,0.04],"color":"BA8D59"},
      {"name":"Indicator lens","modes":["hq"],"xyz":[0,0,1.64],"size":[1.8,1.4,0.26],"color":"E8F3F5","alpha":0.26}
    ]}

## 单份高精度模型构建与复核

在工作目录 D 中准备 layers/geometry.json 和本板 assembly.json。PCB 指向原始 .kicad_pcb，仅有 Gerber 时去掉 --pcb 参数并登记模型来源。MODEL 为实际产品名，不含输出后缀。使用初始化时设置的 MODEL 和 ROOT。

    "$P" "$S/scripts/build.py" "$D/layers/geometry.json" "$ROOT/03-Output" --model "$MODEL" --assembly "$D/assembly.json" --pcb "$PCB" --up=+Y

- 传入初始化后的 03-Output，当前只保留 `<产品名>_3D.step` 和 `<产品名>_3D.png`。发布前校验并归档上一轮文件。--up 指定旋转前的主接口方向。从最终高精度 STEP 回读生成 2560 × 2048 正交 PNG。先将器件面朝向观察者、USB 等主接口朝上，再从观察者视角顺时针旋转 45°，随后绕屏幕水平轴向后倾斜 45°。USB 位于右上，板下端位于左下。使用 #505050 灰色背景，居中留边，完整显示板边和外伸件，不加尺寸线或说明文字。只旋转视图，保持 STEP 坐标不变。
- 仅构建高精度装配。compact.py 仅用于自身生成的 OCCT 文件。保持精细丝印和完整装配，校验板框、孔、焊盘、实体和共享实例。保留精度优先，超过 15 MB 时说明原因。
- verify.py 对比板材、孔壁与正反焊盘。默认 --tol 0.003 mm 是数字转换容差。需排查时单独在工作区运行 verify.py GEOMETRY STEP CHECK_DIR，核对区域数、孔中心、半径、对称差和叠图。金色重合、红色仅源、蓝色仅模型。另查按键、镜片、盖、贴纸、接口高度及净空，现场公差和干涉单独核实。
- 打开同名 PNG 逐项对照实物，避免模型遮挡、缺字、灯芯消失、露铜错误或接口被裁。另按本板装配表回读 HQ，逐项核对位号、可拆件、透明度、印刷与被遮挡部件。检查外露接口的位置和朝向。复核通过后只给出两件成品。视频任务另按 [交接约定](handoff.md) 处理。
