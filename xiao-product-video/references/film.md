# 从新板到成片
先读 [交接约定](handoff.md)。每个项目使用独立的配置、资产、缓存、输出和时间轴。路径均用绝对路径传参，公开包内用相对路径。每次输出选不存在的文件名。

## 从真实模型建场景

- 若有正确版本的 model_manifest.json，连同相邻 parts.npz 一起使用。核对源哈希、轴向、单位、组名、色彩、拆卸方向及待审阅部分。仅 STEP 时用随附 step.py 扫描并制作当前件的 profile；无需另一个技能。GLB 预期单位米，自动转换为毫米，先对照实际尺寸。仅有不分件的面片或单体时做旋转与局部展示，不伪造内部。
- 有现成 .blend 时优先用副本保持相机、动画及材质，核对帧率、帧区间、单位、依赖和用途。无需运行会新建场景的 scene.py。用 --disable-autoexec 加载未知 Blender 文件。检查被动驱动器、约束和丢失贴图，逐项确认可复用性。
- 将 assets/shot.json 复制到项目，另存为 SHOT。按产品调整 seconds、fps、resolution、end_s（秒）、explode_fraction（从开始到完全展开、开始回落、最后合上的四个归一化时间）、name、offer、logo、white_logo。offer 未核准留空，logo 仅 Seeed 使用 true，其他品牌用批准的相对路径或 false。white 为浅色背景的秒区间数组，例如 [[10,16]]。titles 为对象数组，每项包含 time（起止秒）、text、可选 y（中心高度比例）、scale（相对画面宽度）、color。文字在片头或转场清晰展示，勿压住主物体。默认脚本使用简洁字形和浅阴影，复杂价格排版按项目定制。中文用 --font 指定授权且有合适字形的字体。
- INPUT 为 model_manifest.json 或 GLB，SCENE 为新目录。

    "$B" -b --python-exit-code 1 -P "$S/scripts/scene.py" -- "$INPUT" "$SCENE" --film "$SHOT"

生成 scene.blend 和 beats.json。后者按接触帧列出物件与时间。overrides 按清单 id，GLB 按 Blender 对象名称，值含 explode_mm、land。示例 {"J1@1":{"detachable":true,"explode_mm":[2,0,4],"land":0.6}}。以确认的机械结构为准，覆盖前检查连接条件。零位移件静止，整板仍可旋转。装配中没有活动件时删减拆解段并重设镜头。检查从相机看到的包围盒，角度和尺度是起点，长天线、排线、翻面及大位移需重新取景。

## 让镜头属于这块板

在项目内保存定制 Blender Python 或 .blend 副本。按实际功能搭建应用段、驱动灯效、零件或屏幕动画，重新标注接触帧。确认焊接可行性、排针实际间距与方向、接口朝向、供电、限流、共地和装配干涉。缺少支持时选可实证的结构镜头。可在有权限的项目里从示例 .blend 按对象或父级追加工具、灯光和通用配件，不可混入旧板本体。外观、引脚、动画和应用段不会因替换 STEP 自动正确。对完整功能无法验证的段落说明是示意。

## 节奏样片

    "$B" -b --disable-autoexec "$BLEND" --python-exit-code 1 -P "$S/scripts/cache.py" -- "$D/draft.npz"
    "$P" "$S/scripts/film.py" "$SHOT" "$D/draft.npz" "$D/preview.mp4" --draft-width 540 --audio "$MIX"

cache.py 用实际相机、刚体变换和最多五盏面灯生成几何缓存。ModernGL 仅近似反光，跳过高透镜片，不完整表现材质动画、动态点光、柔性形变和复杂材质节点。出现渲染差异、外接灯或屏幕变化时，用真实低采样渲染该段，或全片低采样预览。不要把未表现的动作当作通过审阅。无图形上下文也可运行 render.py --device CPU --samples 2 --percent 50，并用对应实际分辨率的 SHOT 副本合成。草稿不可放大冒充终稿。

## 音轨

用户现有混音确认后直接使用，改文字或画面尽量不动音轨。准备原创音乐及获准的音效，原文件单独保存。按 beats.json 或实际接触帧手工复核，时间=(帧号−起始帧)/fps。鼓点比画面晚或早时调整预留静音与采样起点。mix.py 用秒和线性增益编辑本地授权素材，路径相对清单目录。每个片段 at 为目标落点，in 为源起点，length 为截取时长，edge 为边缘淡化。例：

    {"seconds":18.4,"fade_out":1.8,"clips":[{"file":"bed.wav","gain":0.73},{"file":"seat.wav","in":0.02,"at":7.3,"gain":0.38}]}

    "$P" "$S/scripts/mix.py" "$D/clips.json" "$MIX"

源太短时检查并调整剪辑，避免尾段无声拖沓。已淡出设 fade_out=0。试听接触帧、高潮、转场、结尾和手机扬声器响度。静音样片去掉 --audio，清楚标注。

## 正式渲染及回读

先跑代表性测试帧。以下帧号和预算为示例，改成实际场景的开场、最大展开、最复杂应用及片尾，并选本机实际支持的设备。没有 GPU 则用 CPU。

    "$B" -b --disable-autoexec "$BLEND" --python-exit-code 1 -P "$S/scripts/render.py" -- "$D/probe" --device METAL --samples 16 --probe 1 140 225 461 540 --minutes 20
    "$B" -b --disable-autoexec "$BLEND" --python-exit-code 1 -P "$S/scripts/render.py" -- "$D/Frames" --device METAL --samples 24
    "$P" "$S/scripts/film.py" "$SHOT" "$D/Frames" "$D/master.mp4" --audio "$MIX"

优先使用真实段长加权的稳态耗时，加上启动、合成和缓冲，调整后再次测速，工具的线性采样估算只供初筛。--ranges JSON 允许 [[首帧,末帧,采样上限],…]。成片从第 1 帧开始，恒定整数帧率，确认帧数等于 round(seconds × fps)，PNG 为 RGBA。渲染可按已有 PNG 续跑，设置指纹不一致时用新目录。外部资产变更也要换目录。序列和编码临时文件放本机，不持续写同步盘。检查过程退出状态和文件数量。

film.py 自动解码，核对帧数、时长、音频和抽帧，输出 proof.png。加 --check 可只读视频重新核验并刷新联系表。首尾帧、遮挡、文字边界、爆炸次序、落点、LED 和音量需目视试听。成品另渲主视觉、封面、适用的爆炸图，保留透明底 PNG，并复合品牌背景。把配置、Blender 工程、Logo、必要素材、脚本、字体依赖说明、混音和获准源文件一并打包；将包解到新目录，屏蔽旧路径检查外链，重渲一帧再确认。已有 .blend 的特殊后期要保留原脚本。

## 发布当前成品

按 [项目管理](handoff.md) 设置 ROOT、D 和 MODEL。每轮只发布一次。使用本轮完整成品集，草稿和中间帧留在工作区。

    STAGE="$D/ready"
    mkdir "$STAGE"
    cp "$D/master.mp4" "$STAGE/${MODEL}_Film.mp4"

将约定的封面、字幕、工程包等同轮附件一并复制到 STAGE 后执行以下命令。发布后给出 02-Output 根层的成品路径。

    "$P" "$S/scripts/project.py" publish "$ROOT" "$STAGE"
