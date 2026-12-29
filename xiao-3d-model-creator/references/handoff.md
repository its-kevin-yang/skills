# 项目管理

S 是本技能目录，P 为 Python，BASE 是存放独立项目的父目录。MODEL 采用实际型号，空格用下划线，保留 Plus、Sense 等区别。下例的型号只用于示范。先检查当前项目，继续修改时复用原根目录，新一轮只新建工作目录 D。旧布局不自动迁移。

    MODEL=XIAO_CH32X035
    "$P" "$S/scripts/project.py" doctor
    ROOT=$("$P" "$S/scripts/project.py" init "$BASE/$MODEL") || exit 1
    D=$(mktemp -d "$ROOT/00-Source/work.XXXXXXXX") || exit 1

脚本会自动补齐 _3D，已带后缀不会重复添加。初始化时保存 00-Source/scripts 下的本技能脚本副本。项目定制代码、配置和检查记录也保存在 00-Source。输入只复制，不移动、不覆盖原件。引用另外一个技能的成果时复制所需文件，不依赖对方的目录或缓存。仅当用户要求或任务需要时才建立另一项目。

- 01-User_Input 存放原始 PCB、图纸、数据手册、照片、器件模型及用户提供的原始 Gerber 包。
- 02-PCB_Gerber 放从 PCB 导出的 Gerber、钻孔、贴装坐标及解包后的生产文件，按实际板档修订分开。G 只指向本轮的 Gerber 子目录。
- 03-Output 存放当前一份高精度 STEP 和一张 PNG。按 [执行指南](cad.md) 将其直接传给 build.py。脚本完成新一轮回读和预览检查后，再把上轮成品移入 v1、v2 等，按最大编号递增。首轮不建历史目录。步骤失败时保持已有成品。不要手动在 Output 里创建本轮文件夹。
- 可用 ~/.local/share/xiao-skills/py313/bin/python 或独立虚拟环境，依赖见 references/requirements.txt。

EDA 封装使用 `<产品名>_3D.step`，肉眼核对用 `<产品名>_3D.png`。产品渲染或爆炸视频优先使用同一修订的 `<产品名>_3D.step`。视频工作区独立运行 step.py 扫描 HQ，按本次源文件哈希重建清单和网格。核实坐标、贴装面、部件名称和材质，特别是透镜不透明度、盖下芯片与贴纸的归属。不要直接沿用旧版的网格、位号映射或缓存。近似内件应注明，缺资料时避免展示未经核实的结构。不在建模交付目录中追加文件。
