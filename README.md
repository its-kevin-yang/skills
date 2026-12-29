# XIAO Skills

两个可以独立使用、也可以串联的 Codex 技能。新产品从自己的板档、实物照片和器件资料开始。CH32X035 是演示案例，参数和分镜只适用于对应版本。

| 技能 | 适用任务 | 使用说明 |
| --- | --- | --- |
| [`$xiao-3d-model-creator`](xiao-3d-model-creator/SKILL.md) | 从商品页、Wiki 或板档开始，验证板框、焊盘与钻孔，导出一份高精度 STEP 和一张 45° PNG | [从零开始建模](xiao-3d-model-creator/README.md) |
| [`$xiao-product-video`](xiao-product-video/SKILL.md) | 从 STEP、GLB、Blender 或模型清单制作产品动画，预览节奏，按时间预算精细渲染 | [视频指南](xiao-product-video/references/film.md) |

## 安装

在有仓库访问权限的电脑上克隆项目。下面的命令适用于 macOS 和 Linux。已有同名技能时会跳过，更新前请先检查本地修改。

```sh
gh repo clone its-kevin-yang/skills
cd skills
dest="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$dest"
for skill in xiao-3d-model-creator xiao-product-video; do
  if [ ! -e "$dest/$skill" ]; then
    cp -R "$skill" "$dest/"
  fi
done
```

如只需其中一个技能，复制相应完整目录即可。在 Codex 新会话中输入技能名调用。

## 运行环境

本项目在 macOS、Python 3.13 和 Blender 5.3 上测试过。按任务准备 KiCad、FreeCAD 和 Blender，另建 Python 虚拟环境安装需要的依赖。已有可用环境时可直接运行检查。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r xiao-3d-model-creator/references/requirements.txt -r xiao-product-video/references/requirements.txt
python xiao-3d-model-creator/scripts/project.py doctor
```

## 使用示例

> $xiao-3d-model-creator 请根据当前型号的实物照片、PCB 文件和器件资料建立彩色 STEP，核对双面焊盘与安装高度，导出同名 45° 斜视 PNG。

> $xiao-product-video 用确认过的模型制作英文竖版短片。根据本板功能设计演示，先交带音乐的预览，确认后按 20 分钟预算精渲。

串联使用时，将同一修订的 `<产品名>_3D.step` 交给视频技能，在视频工作区生成清单和网格。详见[模型交接约定](xiao-3d-model-creator/references/handoff.md)。

## 示例素材

[CH32X035 建模案例](xiao-3d-model-creator/references/example.md)包含器件近似模型。[视频案例](xiao-product-video/references/example.md)包含 V9 Blender 场景和关键画面。复用前请核对对应产品、硬件修订及素材授权范围。原始生产板档、渲染缓存和本机环境不随仓库分发。
