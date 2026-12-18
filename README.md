# AI 音乐工作室

一个中文 Codex Skill，帮助你把「提琴要更连绵」「声音像在按键」「想听同一段换成不同乐器」这样的反馈，转成可试听、可比较的修改。

**[下载 ai-music-studio.zip](./ai-music-studio.zip?raw=1)** · [查看工作流程](./ai-music-studio/SKILL.md) · [听感与修订](./ai-music-studio/references/listening.md) · [制作与交付](./ai-music-studio/references/delivery.md)

## 安装

下载上面的压缩包，解压后把整个 `ai-music-studio` 文件夹放入个人技能目录。也可以直接复制仓库中同名的子文件夹。

| 系统 | 安装后应当存在的文件 |
| --- | --- |
| Windows | `%USERPROFILE%\.agents\skills\ai-music-studio\SKILL.md` |
| macOS / Linux | `~/.agents/skills/ai-music-studio/SKILL.md` |

如果 Codex 没有显示这个技能，重启后再试。参见 [Codex 技能文档](https://developers.openai.com/codex/skills/)。

## 试一试

在 Codex 中提供音频、视频或已有工程，再输入你想做的事。

> 用 $ai-music-studio 拆解这段录音，标出钢琴、长弓、短弓和鼓第一次出现及退出的时间，帮我听懂高潮为什么有起伏。

> 用 $ai-music-studio 从合适的公版乐谱改编一段舒缓的纯器乐。让吉他、钢琴和大提琴轮流主奏，先给我同一句的音色对比。

> 用 $ai-music-studio 把现有四季配乐剪成一条短试听，每季取 16 秒，交叉淡化 1 秒，总长 61 秒。

## 包含哪些工具

- `scripts/tempo.py` 用 Python 标准库把变速曲线上的拍位换算成秒数，也能按指定的总时长调整速度。
- `scripts/audition.py` 调用本机 FFmpeg，检查音频时长、响度和真峰值，或从指定片段制作 MP3 短试听。具体命令见[制作与交付](./ai-music-studio/references/delivery.md)。

仓库提供工作流程和两项辅助工具。完整的制作和导出能力取决于可用的音频环境、乐谱与音源。素材、采样库、音乐生成模型和 Ableton Live 软件需另备，包内没有歌曲或个人工程。
