# 项目管理

S 是本技能目录，P 为 Python，BASE 是存放独立项目的父目录。MODEL 采用实际型号，空格用下划线，保留 Plus、Sense 等区别。下例的型号只用于示范。先检查当前项目，继续修改时复用原根目录，新一轮只新建工作目录 D。旧布局不自动迁移。

    MODEL=XIAO_CH32X035
    "$P" "$S/scripts/project.py" doctor
    ROOT=$("$P" "$S/scripts/project.py" init "$BASE/$MODEL") || exit 1
    D=$(mktemp -d "$ROOT/00-Source/work.XXXXXXXX") || exit 1

脚本会自动补齐 _Film，已带后缀不会重复添加。初始化时保存 00-Source/scripts 下的本技能脚本副本。项目定制代码、配置和检查记录也保存在 00-Source。输入只复制，不移动、不覆盖原件。引用另外一个技能的成果时复制所需文件，不依赖对方的目录或缓存。仅当用户要求或任务需要时才建立另一项目。

- 01-User_Input 收集本次使用的原始模型、Logo、参考素材和获准使用的音频。STEP 可来自用户或同修订 3D 项目的当前 HQ 文件。
- Blender 路径设为 B。可编辑场景、脚本、字幕、音轨、扫描和工作预览放在 00-Source 下。大型渲染缓存可使用本地临时盘。最终核验通过后，将本轮完整交付集放入独立的平铺暂存目录 STAGE。工程及依赖需要交付时先打包。只发布成品，不把缓存或中间稿作为历史版本。
- 02-Output 根层直接放当前视频及约定附件。使用 [视频工具](film.md) 最后的 publish 命令发布。首轮不创建历史目录，后续将整套旧成品移到下一个 v1、v2 等子目录，既有历史不动。若生成失败，保留已有成品。

Python 3.13、Blender 5.3 实测。非 Blender 脚本按需用 numpy、Pillow、imageio-ffmpeg、moderngl。STEP 读取用 cadquery-ocp-novtk 8.0.1.1.0，Gerber 用 gerbonara 1.6.3、shapely 2.2。可在新 venv 运行 python -m pip install -r "$S/references/requirements.txt"。Blender 自带 Python，勿注入外部 PYTHONPATH。将工作序列放本地可写目录，云盘仅在文件关闭后同步成品。

## 从任意 STEP 开始

同修订存在两版时，视频选择 _3D_HQ.step。PCB linked models 下共享源定义的实例按位号生成独立对象，保留分面材质。不要按相同源文件名合并对象。核对位号和贴装位置，检查至少两颗同型件能独立移动，并确认端头和主体颜色。

1. 运行首次扫描。结果是 model_manifest.json、parts.npz 和只属于该输入的空白 profile.json。打开清单，定位每个叶节点的 id、装配路径、名称、材料和 AABB。一个组可有多个实体，同一组跨越顶底、同时包含铜与板材等不同物理件时用 --split-solids 重新扫描到新目录，再按实体边界和颜色核查分组；不要将每个实体当作独立可拆器件。合并 STEP 不一定能按真实器件拆分。扫描以 mm 表示。颜色依次检查面、实体、零件的 XCAF 样式，face_overrides 记录按面覆盖。多色复合件要核对渲染结果，尤其是贴纸、焊盘和端子。
2. 在项目内编辑该 profile，校对版本、装配原点、顶面、接口方向和至少两个不对称定位点。source_to_board 为 4×4 齐次矩阵，按行存储，列向量左乘，将源坐标转成板坐标，只接受右手刚体变换。不能仅凭薄轴猜正面。datum 写明坐标约定。PCB 记录厚度、颜色、表面处理和来源。interfaces 按实物填写按键/LED 中心、排针逐孔坐标或其他接口，缺失就不引用。evidence 与 assumptions 分列。不得复制别板的指纹或直接替换哈希。
3. 按产品制作 rules。以 name 或 id 匹配 fnmatch 模式，区分大小写，两个条件同时成立才匹配，后写的字段覆盖前者。对重复名称优先用核对过的装配路径。含方括号或通配符的 ID 用 exact_id 逐字匹配。无规则保持 unmapped 和静止。下面仅说明字段，不指定新板的结构。

    {"name":"J_MAIN","ref":"J_MAIN","group":"connector","material":"metal","color":"#C4CBD0","detachable":false,"explode_mm":[0,0,0],"source":"assembly drawing p.3"}

   材质预设 gold、metal、film、ic、pcb、ink、lens，其他可按实物增加。detachable 指动画可分离。仅对确认可拆件显式指定 detachable 为 true 及非零 explode_mm，land 为收回阶段落点比例 (0,1]。贴纸和印刷应随载体成组移动。按零件检查碰撞和遮挡，不能用固定索引猜主控。需要时按实际位号手工映射。爆炸顺序依据结构，先打开上层，装回时下层先落位。
4. 二次导出至新目录。对照源和预览，完成审阅才允许设 reviewed=true。文件哈希或装配版本变动时重新扫描。清单引用相邻 parts.npz，必须一起复制，保留 HQ STEP、项目 profile、零件索引和修订记录。视频 Skill 可直接读这个目录，无需再安装建模 Skill。

    "$P" "$S/scripts/step.py" "$STEP" "$D/scan"
    "$P" "$S/scripts/step.py" "$STEP" "$D/handoff" --profile "$D/scan/profile.json"

非零返回应检查 invalid_or_surface，区分表面模型与无效实体。只有通过数字检查且完成版本与外观复核才可宣称工程交付。xiao/1 清单内 source_sha256 绑定 STEP，mesh_sha256 绑定网格。几何公差 --tolerance 仅用于可视化三角化，默认 0.006 mm，验证应回到 STEP。不要用未知来源的 pickle、脚本或开启自动执行的 Blender 文件。
