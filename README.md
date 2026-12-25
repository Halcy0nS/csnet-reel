# CSNET Reel

把 CS2 Demo 剪成两种第一人称集锦。用 [CS-NET](https://github.com/Gary2005/cs-net) 的对枪模型选镜头，用 [CS Demo Manager](https://github.com/akiver/cs-demo-manager) 录制，再用 FFmpeg 导出 MP4。独立社区项目。

| 模式 | 你在这次对枪中的结果 | 举例 |
| --- | --- | --- |
| `loss` | 占优却阵亡 | 模型估计你有 90% 胜率，最后输了 |
| `upset` | 逆势击杀 | 模型估计对手有 90% 胜率，你赢了 |

两种模式都按**受害者的预测胜率**从高到低选候选。取样点通常在击杀前 2 秒，无有效预测的对枪跳过。排名是相对的，候选不足时也可能选入接近五五开的镜头。模型估计不能直接衡量操作水平。

## 准备环境

面向 Windows 和 64 tick CS2 回放。使用 Python 3.11–3.13，录制前按 [视频指南](https://cs-demo-manager.com/docs/guides/video) 配好 CS Demo Manager（原工作流用 3.20.1）、HLAE、Steam 和 CS2。确保终端能运行 `csdm video --help` 和 `ffmpeg -version`，FFmpeg 需要 libx264 和 AAC。

在本仓库根目录用 PowerShell 执行。评分脚本调用上游内部接口，因此示例固定了开发时的版本。按上游说明准备对应地图的 OBJ 和校准后的 aim 权重。

```powershell
git clone https://github.com/Gary2005/cs-net.git ../cs-net
git -C ../cs-net checkout 393aece4dcb730135365d3f540e076380034fab4
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r ../cs-net/requirements.txt
Push-Location ../cs-net
python -m scripts.download_models
Pop-Location
```

## 从 Demo 到成片

将示例 SteamID64 和 Demo 路径换成自己的。首次建议只试一场、用 `--top 2` 检查相机和录制时间。评分在 CPU 上运行，长比赛可能需要较多内存。只加载可信的源码和模型。

```powershell
$aim = "../cs-net/models/aim/20261207-141313-calibrated.pt"
python score.py ../cs-net $aim 00000000000000000 scores game1.dem game2.dem --mode loss
python reel.py plan run --scores scores --top 50 --pick 20
python reel.py record run
python reel.py cut run
```

1. 每场输出一个评分 JSON。同一目录只放同一玩家、同一模式的评分，Demo 文件名不能重复。做逆势击杀时换用 `--mode upset` 和新的评分、输出目录。
2. `plan` 创建新目录，写出分场任务和随机编号的盲选页。录制默认用 libx264，可加 `--codec h264_amf` 或 `--codec h264_nvenc`。配置采用 1080p60，关闭 X 光和玩家语音，保留游戏声。
3. **只有 record 会启动录制**。先登录 Steam，退出 CS2 与对战平台，只用于离线回放。CS Demo Manager 可能安装依赖、启动和关闭游戏。请先预分析同一份 Demo，核对首条 POV。只运行自己生成的任务，生成后不要移动目录。中断后重跑会跳过有非空文件的 tick 区间，损坏的片段要先移走。已有录屏可按 `run/render/<任务号>/sequence-1-tick-起点-to-终点.mp4` 放置后执行 `python reel.py collect run`。
4. `cut` 默认按模型排名从末位剪到第一，生成 `run/reel.mp4`。阵亡镜头按 tick 估算死亡时刻，默认再留 9 帧（0.15 秒），可用 `--hold -1` 保留整段。录屏起点偏移会影响截点。需要带音轨的同分辨率素材，预留副本和转码空间。用 `--output other.mp4` 另存。

### 自己挑镜头

录完打开 `run/review.html`，方向键切换，空格播放，S 选择，R 重播。选满指定数量可揭晓排名。随时导出非空选择，将下载文件放在当前目录后运行下方命令。按 JSON 中 chosen 的编号顺序剪辑，可自行调序。页面仅隐藏分数，查看源码可以读到排名。

```powershell
python reel.py cut run --selection CSNET-selection.json --output picks.mp4
```

### 已有比赛统计 JSON

独立工具 `python csnet_clips.py stats.json game.dem 00000000000000000 plans --threshold 0.8` 接受 CS-NET 比赛级 /api/ai/stats 返回值。它按固定阈值筛选两类对枪，合并同回合重叠窗口，导出 CS Demo Manager 配置、POVForge 镜头表和 review.json。这条路径只生成计划，可单独使用，不接上面的 run 目录。

## 测试与发布范围

运行 `python -m unittest -v`，无需游戏或模型。测试覆盖概率方向、录制排序、续录、缺片与跨批次选择。游戏更新可能影响回放，首次录制请手动检查。

本仓库以 MIT 许可发布工作流代码。上游软件、地图、权重、比赛录像、个人战绩卡、定制片尾和音乐均未随仓库分发。评分和任务文件包含本地路径及玩家标识，公开成片前请检查画面和声音。
