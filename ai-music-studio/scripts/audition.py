"""分析本地音频或视频的第一个音轨，或从指定片段剪出有交叉淡化的短试听。

只使用本地的 Python 标准库和 FFmpeg。相同起点与长度可用于比较音色。
"""
import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

RATE = 48000


def find_ffmpeg(option):
    exe = option or os.environ.get("FFMPEG_BINARY") or shutil.which("ffmpeg")
    if not exe:
        try:
            import imageio_ffmpeg
            exe = imageio_ffmpeg.get_ffmpeg_exe()
        except (ImportError, RuntimeError):
            raise ValueError("请用 --ffmpeg 指明本机 FFmpeg 可执行文件，或使用带 imageio-ffmpeg 的环境。")
    return exe


def run(exe, *args):
    cmd = [exe, "-hide_banner", "-nostdin", "-nostats", "-xerror", "-n", *map(str, args)]
    ret = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log = ret.stderr.decode("utf-8", "replace")
    if ret.returncode:
        raise ValueError(log[-750:].strip() or f"FFmpeg 返回 {ret.returncode}")
    return log


def source(path):
    f = Path(path).expanduser().resolve(strict=True)
    if not f.is_file() or str(f).startswith(("\\\\", "//")):
        raise ValueError(f"需要本地文件 {path}")
    return ["-protocol_whitelist", "file,pipe", "-i", str(f)]


def inspect(exe, path):
    filters = ("astats=metadata=0:reset=0:measure_perchannel=none:measure_overall=Number_of_samples,"
               "ebur128=peak=true:framelog=verbose")
    log = run(exe, *source(path), "-map", "0:a:0", "-af", filters, "-f", "null", "-")

    def read(pattern):
        matches = re.findall(pattern, log, re.M)
        if not matches:
            raise ValueError(f"无法读取 {path} 的音频数据，请检查 FFmpeg 的 astats 和 ebur128 支持。")
        return matches[-1]

    rate, layout = read(r"^\s*Stream #0:[^\r\n]*Audio:.*?(\d+) Hz,\s*([^,\r\n]+)")
    frames = int(read(r"^\[Parsed_astats[^]]*\]\s+Number of samples:\s+(\d+)"))
    if not frames:
        raise ValueError(f"音频为空 {path}")
    peak = float(read(r"^\s*Peak:\s+([-\d.inf]+)\s+dB(?:FS|TP)"))
    lufs = float(read(r"^\s*I:\s+([-\d.inf]+)\s+LUFS"))
    return dict(file=str(path), sample_rate=int(rate), channels=layout, frames=frames,
                seconds=round(frames / int(rate), 7), integrated_lufs=lufs,
                true_peak_dbtp=peak if math.isfinite(peak) else None)


def samples(value):
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ValueError("秒数须为非负有限数")
    return round(value * RATE)


def preview(exe, args):
    target = Path(args.out).expanduser().absolute()
    if target.exists():
        raise ValueError(f"目标已存在，请另选输出文件名 {target}")
    if target.suffix.lower() != ".mp3":
        raise ValueError("短试听的目标文件名须以 .mp3 结尾")
    size, overlap = samples(args.seconds), samples(args.fade)
    if size < 1 or overlap * 2 > size:
        raise ValueError("片段长度必须为正，淡化不能超过片段的一半")
    count = len(args.clip)
    expected = count * size - (count - 1) * overlap
    streams, chain = [], []
    for i, (path, start) in enumerate(args.clip):
        streams.extend(source(path))
        a = samples(start)
        chain.append(f"[{i}:a:0]aresample={RATE},aformat=sample_fmts=fltp:channel_layouts=stereo,"
                     f"atrim=start_sample={a}:end_sample={a+size},asetpts=PTS-STARTPTS[c{i}]")
    label = "c0"
    for i in range(1, count):
        join = f"acrossfade=ns={overlap}:c1=qsin:c2=qsin" if overlap else "concat=n=2:v=0:a=1"
        chain.append(f"[{label}][c{i}]{join}[j{i}]")
        label = f"j{i}"
    if overlap:
        chain.append(f"[{label}]afade=t=in:ns={overlap}:curve=qsin,"
                     f"afade=t=out:ss={expected-overlap}:ns={overlap}:curve=qsin[result]")
        label = "result"
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        wav = Path(tmp) / "mix.wav"
        run(exe, *streams, "-filter_complex", ";".join(chain), "-map", f"[{label}]",
            "-map_metadata", "-1", "-c:a", "pcm_f32le", wav)
        check = inspect(exe, wav)
        if check["frames"] != expected or check["sample_rate"] != RATE:
            raise ValueError("试听长度不符，请检查每个起点之后是否有足够的音频。")
        if check["true_peak_dbtp"] is None:
            raise ValueError("选中的片段全静音，请复查起点。")
        gain = min(0., -1.8 - check["true_peak_dbtp"])
        for attempt in range(2):
            mp3 = Path(tmp) / f"preview-{attempt}.mp3"
            run(exe, *source(wav), "-af", f"volume={gain:.4f}dB", "-c:a", "libmp3lame",
                "-b:a", "224k", "-metadata", f"title={target.stem}", mp3)
            info = inspect(exe, mp3)
            if info["frames"] != expected or info["sample_rate"] != RATE:
                raise ValueError("MP3 回读长度不符，未保存试听。")
            peak = info["true_peak_dbtp"]
            if peak is None:
                raise ValueError("MP3 回读全静音，未保存试听。")
            if peak <= -1.0:
                break
            gain -= peak + 1.8
        else:
            raise ValueError("两次编码后峰值余量仍不足，未保存试听。")
        with mp3.open("rb") as src, target.open("xb") as dst:
            shutil.copyfileobj(src, dst)
    info.update(file=str(target), uniform_gain_db=round(gain, 3),
                starts_seconds=[round(i * (size-overlap)/RATE, 7) for i in range(count)])
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg", help="本机 FFmpeg 程序路径")
    cmd = parser.add_subparsers(required=True, dest="action")
    cmd.add_parser("inspect", help="完整解码并测量").add_argument("files", nargs="+")
    edit = cmd.add_parser("preview", help="单段截取或多段串听，输出新的 MP3")
    edit.add_argument("--clip", nargs=2, metavar=("文件", "起始秒"), action="append", required=True)
    edit.add_argument("--seconds", type=float, default=16, help="每段长度，默认 16 秒")
    edit.add_argument("--fade", type=float, default=1, help="首尾及片段间淡化秒数，0 为硬接")
    edit.add_argument("--out", required=True, help="新文件路径，父目录需已存在")
    args = parser.parse_args()
    try:
        exe = find_ffmpeg(args.ffmpeg)
        result = ([inspect(exe, f) for f in args.files] if args.action == "inspect"
                  else preview(exe, args))
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (ValueError, OverflowError, OSError) as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
