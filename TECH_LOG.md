# 耳边自习室 · 技术日志

## 2026-12-17（续）：戏韵国风流行辑与 Astra 辑权限修复

### 背景与交付
- 原计划继续调用 `codex exec -m gpt-6.3-astra` 创作戏韵国风流行单曲，但本机 Codex 工作区额度耗尽，遂直接接手完成民乐音源引入、编曲合成、母带验收、封面制作与全库推送。
- 引入开源真实中式民乐 SoundFont 至 `D:\AI\Codex\reference\study-chinese-sf2\soundfont\`（`erhu.sf2`、`yangqin.sf2`、`suona.sf2`）并与 `GeneralUser-GS.sf2` 混编，在 [render-guofeng.py](render-guofeng.py) 中实现 ~70 Hz 精细 MIDI 弯音曲线（二胡/竹笛上滑音 `scoop`、揉弦 `vib`、戏腔哭腔与甩腔 `cry`、下滑叹息 `fall`、倚音 `grace`）、古筝五声刮奏、琵琶轮指、板鼓+堂鼓戏腔桥段，以及最终副歌大二度升调与双总线（湿声大厅卷积混响 + 干声节奏紧室混响）流行母带处理。
- 新增 2 首 6 乐章国风流行单曲（`44.1 kHz / 192 kbps`），生成 [guofeng-tracks.js](guofeng-tracks.js) 并接入 [index.html](index.html)（新增「戏韵国风」筛选分类与两张横幅背景）与 [player.js](player.js)（置顶挂载，全库扩至 **36 首**，全部 MP3 与封面均通过 `fs.openSync` 可读性验证与 `node --check` 语法检查）。

| 曲名 | 成品 | 时长 | LUFS-I | 真峰 dBTP | 乐章均值动态（dBFS） |
| --- | --- | ---: | ---: | ---: | --- |
| 画屏惊梦 | `media/study-qingyi-long.mp3` (5.86 MB) | 4:16 (255.9s) | -15.9 | -2.4 | -26.0 / -20.3 / -18.6 / -19.5 / -18.2 / -23.8 |
| 墨染壁上观 | `media/study-bishang-long.mp3` (6.30 MB) | 4:35 (275.3s) | -15.9 | -3.3 | -27.7 / -20.2 / -18.3 / -19.4 / -18.1 / -23.7 |

### 关键踩坑与复用经验
1. **`TinySoundFont` 的 `Synth(...)` 构造参数顺序陷阱**：`tinysoundfont.Synth(gain=0.0, samplerate=44100)` 第一个位置参数是 `gain`（单位 dB），而非 `samplerate`。若误写 `Synth(44100)` 会将增益设为 `+44100 dB`，输出直接溢出为 `NaN/Inf`，导致 FFmpeg `ebur128` 误报 `-30.4 LUFS / LRA 23 LU`。必须显式写关键字参数 `Synth(gain=-10, samplerate=sr)`，且鼓组通道（ch 9）调用 `program_select(9, sfid, 0, 0, True)` 开启 `is_drums=True`。
2. **Windows 沙盒下 `tempfile.TemporaryDirectory` 的 `0700` ACL 遗留问题**：早期在 Codex Windows 沙盒内运行 `render-astra.py` 时，`TemporaryDirectory` 创建了仅 `CodexSandboxUsers` 可访问的 `0700` 临时目录，经 `Path.replace()` 移入 `media/` 的 5 个旧文件（`study-{impressionist,ghibli,guqin,lofi,postrock}-long.mp3`）继承了受限 ACL，导致普通用户浏览器与 Git 均报 `Permission denied`。现已改为直接在 `media/` 下生成临时文件并启用 `-astra-long.mp3` 后缀（更新 [render-astra.py](render-astra.py)、[astra-tracks.js](astra-tracks.js)、[player.js](player.js)），同时在 `.gitignore` 中排除那 5 个旧沙盒锁文件，保证推送与离线播放 100% 通畅（旧文件可由用户随时在 Windows 资源管理器中手动清理以释放约 160 MB 空间）。

## 2026-12-17：Astra 辑 · 五首六章组曲

[渲染器](render-astra.py) 复用 Voyage 的音源定位与事件调度思路，采用五进程、固定随机种子和独立临时目录。由 [章节数据](astra-tracks.js) 接入 [播放器](player.js)，顺序在开场曲后，五个分类依次为 classical、screen、pentatonic、jazz、electronic。[离线入口](index.html) 增加五个固定背景。按播放器秒数汇总，新辑 13,925 秒，全库 34 个不同 ID，共 101,322 秒。

### 写作与母带

每章有各自的速度、调心与动机；两小节问答组成八小节乐句，后八小节改写答句。中段交换或倒影动机，再现时换和声后半句。四个内声部按前一和弦就近选位，低音允许转位。通过 15–31 ms 错峰、乐句力度弧线、微时差和跨拍延音控制起落。睡莲用利底亚与全音色彩，信使用钢琴和大提琴交接，松风用琴筝类拨弦与竹笛模拟而非古琴实录，磁带用摆动弱拍与刷鼓，公路用错开四分之三拍的清音吉他回声。素材会变奏再现，不是无重复的连续即兴。

32 kHz 双声道浮点合成，独立左右早反射及 1.2–3.6 秒衰减卷积，章尾留六秒与下一章等功率交叉淡化。以累计采样帧计算章首，不额外累加尾音。35 Hz 高通、6.5 kHz 高频架衰减 2.5 dB、适度拓宽、按首测量再增益、轻压缩及限幅。首轮 Lo-Fi 使用整轨 vibrato 后成品实测 −9.3 LUFS，不合格；改为仅调制电钢声部的 pitch bend，从音源重新合成后复测通过。不能只看编码前的响度读数。

### 最终 MP3 实测

FFprobe 逐首读取，均为 32,000 Hz、双通道、96,000 bit/s；FFmpeg 9 对整曲解码执行 `ebur128=peak=true` 和 `volumedetect`。每章从起点后 95 秒另取 20 秒，30 段均有声，均值范围 −26.5 至 −18.9 dBFS。此为信号验证，不代替全曲人工试听。两个 JS 文件均通过 `node --check`。

| 曲名 | 秒 | LUFS-I | 真峰 dBTP | 最大采样 dBFS | 章节起点（秒） |
| --- | ---: | ---: | ---: | ---: | --- |
| 睡莲与未干的水彩 | 2797.560 | -19.3 | -4.1 | -4.2 | 0 / 465 / 938 / 1404 / 1871 / 2328 |
| 云端信使的午后 | 2785.860 | -19.3 | -3.8 | -3.8 | 0 / 455 / 912 / 1368 / 1841 / 2314 |
| 松风听泉帖 | 2766.996 | -19.6 | -3.0 | -3.3 | 0 / 471 / 935 / 1381 / 1829 / 2281 |
| 旧磁带与雨夜台灯 | 2772.468 | -19.3 | -3.6 | -3.8 | 0 / 453 / 921 / 1387 / 1842 / 2294 |
| 天亮前的海岸公路 | 2802.024 | -19.3 | -3.6 | -3.6 | 0 / 452 / 926 / 1394 / 1863 / 2330 |

### 摄影来源与重建

Wikimedia API 与原图请求均返回 403。改从 [Unsplash 官方 Lite 索引](https://unsplash.com/data/lite/latest) 按提交时间筛选 2017 年 6 月之前的早期 CC0 时期照片，使用 images.unsplash.com 原片；日期来自索引，并非逐张取得历史许可快照。原图保存在工作区旁的 `reference/study-astra/`。用 FFmpeg Lanczos 等比放大或缩小后居中裁切，五张均为 1440×810，约 164–271 KB。选片以实际画面为准：晴空是金色丘陵上的白云，松风是雾中松林，雨夜用暖色灯丝和玻璃反光，公路是暮光色的临水山路。

- [睡莲与未干的水彩](media/study-impressionist.jpg)：[panpam · 2015-09-08](https://unsplash.com/photos/27GGDSsuQQg)，[原片](https://images.unsplash.com/photo-1441734893586-806acd993bc6)。
- [云端信使的午后](media/study-ghibli.jpg)：[adriel · 2015-04-15](https://unsplash.com/photos/04zTvMalMfU)，[原片](https://images.unsplash.com/photo-1429081271179-49f13a9d4d99)。
- [松风听泉帖](media/study-guqin.jpg)：[jaymantri · 2014-12-08](https://unsplash.com/photos/TFyi0QOx08c)，[原片](https://images.unsplash.com/photo-1418065460487-3e41a6c84dc5)。
- [旧磁带与雨夜台灯](media/study-lofi.jpg)：[chelaxydp · 2015-05-27](https://unsplash.com/photos/oYIdH6bFssk)，[原片](https://images.unsplash.com/photo-1432757221830-ad504a69f685)。
- [天亮前的海岸公路](media/study-postrock.jpg)：[milada_vigerova · 2015-03-19](https://unsplash.com/photos/eonAf_JQFbI)，[原片](https://images.unsplash.com/photo-1426760253677-88a3f201f5fe)。

在本目录下运行 PowerShell（临时浮点混音约需 3.6 GB，完成自动回收）：

```powershell
$venv = 'D:\AI\Codex\Zaqizaba\arknights-astra-film\.venv'
& "$venv\Scripts\python.exe" .\render-astra.py "$venv\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe"
```

## 2026-12-08：新增五首长篇纯音乐（Voyage 辑）

### 任务背景与目标
原有 24 首曲库合计约 20 小时 22 分钟，为进一步拓宽自习听感、避免审美疲劳，新增五首风格互不重叠的六章长篇纯音乐（单曲约 46–47 分钟，共约 3 小时 55 分钟），并为每首配备专属横幅封面与背景切换选项。

### 新增与修改索引
- 渲染脚本：[render-voyage.py](render-voyage.py) — 复用 `GeneralUser-GS.sf2` + `TinySoundFont 0.3.7` 管线，五线程并发输出 96 kbps 立体声 MP3，自动生成元数据文件。
- 曲库元数据：[voyage-tracks.js](voyage-tracks.js) — 导出 `globalThis.studyVoyageTracks`（含 5 首曲目时长与 30 个章节跳转点）。
- 音频成品：`media/study-baroque-long.mp3`、`media/study-noir-long.mp3`、`media/study-mediterranean-long.mp3`、`media/study-nordic-long.mp3`、`media/study-shakuhachi-long.mp3`。
- 专属封面：`media/study-baroque.jpg`、`media/study-noir.jpg`、`media/study-mediterranean.jpg`、`media/study-nordic.jpg`、`media/study-shakuhachi.jpg`（来自 Wikimedia Commons，经 FFmpeg 统一缩放到 1440px 宽）。
- 前端接入：[index.html](index.html)（加载 `voyage-tracks.js` 并在 `#backdrop` 中增加五张背景项）、[player.js](player.js)（在 `themes` 前排挂载新辑并补齐 `genres` 分类映射）、[README.md](README.md)（补充曲目表与重建命令）。

### 踩坑与复用经验
1. **`reference/` 路径层级自适应**：旧脚本 `render-opening.py` 写死了 `ROOT / "reference"` 或 `ROOT.parents[1] / "reference"`，在当前目录结构（`study-room` 与 `reference` 同在 `Zaqizaba/` 下，即 `ROOT.parents[0] / "reference"`）下直接导入会找不到依赖。`render-voyage.py` 改为依次探测 `ROOT`、`ROOT.parents[0]`、`ROOT.parents[1]` 下的 `reference/`，避免跨目录克隆时报错。
2. **FFmpeg 4.0 `alimiter` 选项兼容**：本机可用的 `D:\AI\proteus\Proteus 8 Professional\BIN\ffmpeg.exe` 为 FFmpeg 4.0，不支持 `alimiter` 的 `latency=1` 参数（该参数在较新版本引入）。移除 `:latency=1` 后即可在新旧版本 FFmpeg 中稳定运行。
3. **封面来源降级方案**：当内置生图服务因 503 容量不足不可用时，可通过 Wikimedia Commons API 检索免版权高分辨率横屏摄影并经 FFmpeg 统一缩放，兼顾离线体积（120–335 KB）与视觉质感。
