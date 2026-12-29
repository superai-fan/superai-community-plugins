"""Pure-Python WAV DSP & Tone Lab using only Python 3.12 stdlib."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import wave
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-wav-dsp-lab"

SUPPORTED_WAVEFORMS = ("sine", "square", "triangle", "sawtooth")
DEFAULT_SAMPLE_RATE = 44100
MIN_DBFS = -120.0

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "synthesize_tone",
        "description": "Synthesize tones, sweeps, or multi-note chimes to a 16-bit PCM WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_path": {"type": "string", "description": "Destination WAV file path."},
                "sample_rate": {"type": "integer", "default": 44100, "minimum": 8000, "maximum": 96000},
                "channels": {"type": "integer", "default": 1, "minimum": 1, "maximum": 2},
                "waveform": {"type": "string", "enum": list(SUPPORTED_WAVEFORMS), "default": "sine"},
                "freq_hz": {"type": "number", "default": 440.0, "description": "Frequency for single tone."},
                "end_freq_hz": {"type": "number", "description": "Optional sweep target frequency."},
                "duration_ms": {"type": "number", "default": 500.0},
                "amplitude": {"type": "number", "default": 0.6, "minimum": 0.0, "maximum": 1.0},
                "fade_in_ms": {"type": "number", "default": 10.0},
                "fade_out_ms": {"type": "number", "default": 25.0},
                "gap_ms": {"type": "number", "default": 30.0},
                "notes": {
                    "type": "array",
                    "description": "Optional sequence of {freq_hz, duration_ms, amplitude, waveform} notes.",
                    "items": {"type": "object"},
                },
            },
            "required": ["output_path"],
        },
    },
    {
        "name": "process_wav",
        "description": "Apply mono downmix, DC-offset removal, FIR low/high-pass filter, normalization, and fades.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "mono": {"type": "boolean", "default": False},
                "remove_dc": {"type": "boolean", "default": False},
                "lowpass_hz": {"type": "number"},
                "highpass_hz": {"type": "number"},
                "fir_taps": {"type": "integer", "default": 31, "minimum": 5, "maximum": 255},
                "normalize_mode": {"type": "string", "enum": ["none", "peak", "rms"], "default": "peak"},
                "target_peak_dbfs": {"type": "number", "default": -1.0},
                "target_rms_dbfs": {"type": "number", "default": -18.0},
                "fade_in_ms": {"type": "number", "default": 0.0},
                "fade_out_ms": {"type": "number", "default": 0.0},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "analyze_wav",
        "description": "Measure peak/RMS dBFS, crest factor, DC offset, clipping, and silence metrics for a WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "clip_threshold": {"type": "number", "default": 0.999},
                "silence_dbfs": {"type": "number", "default": -50.0},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "design_fir_kernel",
        "description": "Design a Hamming-windowed sinc FIR low-pass or high-pass filter kernel.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sample_rate": {"type": "integer", "default": 44100},
                "cutoff_hz": {"type": "number"},
                "num_taps": {"type": "integer", "default": 31},
                "filter_type": {"type": "string", "enum": ["lowpass", "highpass"], "default": "lowpass"},
            },
            "required": ["cutoff_hz"],
        },
    },
]


def _clamp(value: float, low: float = -1.0, high: float = 1.0) -> float:
    if value < low:
        return low
    if value > high:
        return high
    return value


def _linear_to_dbfs(value: float) -> float:
    if value <= 0.0:
        return MIN_DBFS
    return round(max(MIN_DBFS, 20.0 * math.log10(value)), 4)


def _dbfs_to_linear(dbfs: float) -> float:
    return math.pow(10.0, dbfs / 20.0)


def _oscillator(waveform: str, phase: float) -> float:
    wrapped = phase % (2.0 * math.pi)
    if waveform == "sine":
        return math.sin(wrapped)
    if waveform == "square":
        return 1.0 if math.sin(wrapped) >= 0.0 else -1.0
    if waveform == "triangle":
        return (2.0 / math.pi) * math.asin(math.sin(wrapped))
    if waveform == "sawtooth":
        return (wrapped / math.pi) - 1.0
    raise ValueError(f"Unsupported waveform: {waveform}. Expected one of {SUPPORTED_WAVEFORMS}.")


def _unpack_samples(raw: bytes, sample_width: int) -> list[float]:
    if sample_width == 1:
        count = len(raw)
        ints = struct.unpack(f"<{count}B", raw)
        return [(s - 128) / 128.0 for s in ints]
    if sample_width == 2:
        count = len(raw) // 2
        ints = struct.unpack(f"<{count}h", raw)
        return [s / 32768.0 for s in ints]
    if sample_width == 3:
        samples: list[float] = []
        for idx in range(0, len(raw), 3):
            b0, b1, b2 = raw[idx], raw[idx + 1], raw[idx + 2]
            val = b0 | (b1 << 8) | (b2 << 16)
            if val & 0x800000:
                val -= 0x1000000
            samples.append(val / 8388608.0)
        return samples
    if sample_width == 4:
        count = len(raw) // 4
        ints = struct.unpack(f"<{count}i", raw)
        return [s / 2147483648.0 for s in ints]
    raise ValueError(f"Unsupported WAV sample width: {sample_width} bytes.")


def read_wav_pcm(path: str | Path) -> tuple[list[list[float]], int, int]:
    """Read a PCM WAV file and return (per_channel_samples, sample_rate, sample_width)."""
    wav_path = Path(path)
    if not wav_path.exists():
        raise FileNotFoundError(f"WAV file not found: {wav_path}")
    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        sample_width = wf.getsampwidth()
        sample_rate = wf.getframerate()
        frames = wf.getnframes()
        comp_type = wf.getcomptype()
        if comp_type != "NONE":
            raise ValueError(f"Only uncompressed PCM WAV is supported, got {comp_type}.")
        raw = wf.readframes(frames)
    if channels < 1:
        raise ValueError("WAV file must contain at least 1 channel.")
    interleaved = _unpack_samples(raw, sample_width)
    per_channel = [interleaved[ch::channels] for ch in range(channels)]
    return per_channel, sample_rate, sample_width


def write_wav_pcm(
    path: str | Path,
    channel_data: list[list[float]],
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    sample_width: int = 2,
) -> dict[str, Any]:
    """Write normalized float samples in [-1.0, 1.0] to a PCM WAV file."""
    if not channel_data or not channel_data[0]:
        raise ValueError("Cannot write empty audio data.")
    channels = len(channel_data)
    num_frames = len(channel_data[0])
    for ch_samples in channel_data:
        if len(ch_samples) != num_frames:
            raise ValueError("All channels must have identical frame counts.")
    if sample_width not in (1, 2, 4):
        raise ValueError("write_wav_pcm supports sample_width of 1, 2, or 4 bytes.")
    if sample_rate <= 0:
        raise ValueError("sample_rate must be positive.")

    interleaved: list[int] = []
    for idx in range(num_frames):
        for ch in range(channels):
            sample = _clamp(channel_data[ch][idx], -1.0, 1.0)
            if sample_width == 1:
                interleaved.append(int(round(sample * 127.0 + 128.0)))
            elif sample_width == 2:
                interleaved.append(int(round(max(-32768.0, min(32767.0, sample * 32767.0)))))
            else:
                interleaved.append(int(round(max(-2147483648.0, min(2147483647.0, sample * 2147483647.0)))))

    fmt_map = {1: "B", 2: "h", 4: "i"}
    packed = struct.pack(f"<{len(interleaved)}{fmt_map[sample_width]}", *interleaved)
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(sample_rate)
        wf.writeframes(packed)
    return {
        "output_path": str(out_path),
        "sample_rate": sample_rate,
        "channels": channels,
        "frames": num_frames,
        "duration_ms": round(num_frames * 1000.0 / sample_rate, 3),
        "bytes_written": out_path.stat().st_size,
    }


def apply_fade(
    samples: list[float],
    sample_rate: int,
    fade_in_ms: float = 0.0,
    fade_out_ms: float = 0.0,
) -> list[float]:
    """Apply linear fade-in and fade-out envelopes to a mono sample list."""
    out = list(samples)
    total = len(out)
    if total == 0:
        return out
    in_len = min(total, max(0, int(round(sample_rate * max(0.0, fade_in_ms) / 1000.0))))
    out_len = min(total, max(0, int(round(sample_rate * max(0.0, fade_out_ms) / 1000.0))))
    for idx in range(in_len):
        out[idx] *= idx / in_len
    for idx in range(out_len):
        pos = total - 1 - idx
        out[pos] *= idx / out_len
    return out


def downmix_mono(channel_data: list[list[float]]) -> list[list[float]]:
    """Downmix multi-channel audio into a single averaged mono channel."""
    if not channel_data:
        return []
    channels = len(channel_data)
    if channels == 1:
        return [list(channel_data[0])]
    num_frames = len(channel_data[0])
    mono = [
        sum(channel_data[ch][i] for ch in range(channels)) / channels
        for i in range(num_frames)
    ]
    return [mono]


def remove_dc_offset(channel_data: list[list[float]]) -> tuple[list[list[float]], list[float]]:
    """Subtract the arithmetic mean of each channel to remove DC bias."""
    result: list[list[float]] = []
    offsets: list[float] = []
    for ch_samples in channel_data:
        if not ch_samples:
            result.append([])
            offsets.append(0.0)
            continue
        mean_val = sum(ch_samples) / len(ch_samples)
        offsets.append(round(mean_val, 8))
        result.append([s - mean_val for s in ch_samples])
    return result, offsets


def design_fir_kernel(
    sample_rate: int,
    cutoff_hz: float,
    num_taps: int = 31,
    filter_type: str = "lowpass",
) -> list[float]:
    """Build a normalized Hamming-windowed sinc FIR low-pass or high-pass kernel."""
    if sample_rate <= 0:
        raise ValueError("sample_rate must be positive.")
    nyquist = sample_rate / 2.0
    if not (0.0 < cutoff_hz < nyquist):
        raise ValueError(f"cutoff_hz ({cutoff_hz}) must be strictly between 0 and Nyquist ({nyquist}).")
    if filter_type not in ("lowpass", "highpass"):
        raise ValueError(f"filter_type must be 'lowpass' or 'highpass', got {filter_type}.")
    taps = int(num_taps)
    if taps < 5:
        raise ValueError("num_taps must be at least 5.")
    if taps % 2 == 0:
        taps += 1

    norm_cutoff = cutoff_hz / sample_rate
    center = (taps - 1) / 2.0
    kernel: list[float] = []
    for n in range(taps):
        shifted = n - center
        if shifted == 0.0:
            sinc_val = 2.0 * norm_cutoff
        else:
            sinc_val = math.sin(2.0 * math.pi * norm_cutoff * shifted) / (math.pi * shifted)
        window = 0.54 - 0.46 * math.cos(2.0 * math.pi * n / (taps - 1))
        kernel.append(sinc_val * window)

    gain = sum(kernel)
    if gain != 0.0:
        kernel = [c / gain for c in kernel]

    if filter_type == "highpass":
        center_idx = taps // 2
        kernel = [-c for c in kernel]
        kernel[center_idx] += 1.0
    return kernel


def apply_fir(samples: list[float], kernel: list[float]) -> list[float]:
    """Convolve samples with an FIR kernel using zero-phase center alignment."""
    n = len(samples)
    k = len(kernel)
    if n == 0 or k == 0:
        return list(samples)
    half = k // 2
    output: list[float] = []
    for i in range(n):
        acc = 0.0
        for j in range(k):
            src_idx = i + j - half
            if 0 <= src_idx < n:
                acc += samples[src_idx] * kernel[j]
        output.append(acc)
    return output


def normalize_gain(
    channel_data: list[list[float]],
    mode: str = "peak",
    target_peak_dbfs: float = -1.0,
    target_rms_dbfs: float = -18.0,
) -> tuple[list[list[float]], float]:
    """Scale all channels uniformly by peak or RMS target dBFS."""
    if mode == "none":
        return [list(ch) for ch in channel_data], 1.0
    flat = [s for ch in channel_data for s in ch]
    if not flat:
        return [list(ch) for ch in channel_data], 1.0

    peak = max(abs(s) for s in flat)
    if peak == 0.0:
        return [list(ch) for ch in channel_data], 1.0

    if mode == "peak":
        target = _dbfs_to_linear(target_peak_dbfs)
        scale = target / peak
    elif mode == "rms":
        rms = math.sqrt(sum(s * s for s in flat) / len(flat))
        if rms == 0.0:
            return [list(ch) for ch in channel_data], 1.0
        target = _dbfs_to_linear(target_rms_dbfs)
        scale = target / rms
        if peak * scale > 0.9999:
            scale = 0.9999 / peak
    else:
        raise ValueError(f"Unsupported normalize_mode: {mode}.")

    scaled = [[_clamp(s * scale, -1.0, 1.0) for s in ch] for ch in channel_data]
    return scaled, round(scale, 6)


def synthesize_tone(
    output_path: str | Path,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    channels: int = 1,
    waveform: str = "sine",
    freq_hz: float = 440.0,
    end_freq_hz: float | None = None,
    duration_ms: float = 500.0,
    amplitude: float = 0.6,
    fade_in_ms: float = 10.0,
    fade_out_ms: float = 25.0,
    gap_ms: float = 30.0,
    notes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Synthesize a single tone, frequency sweep, or multi-note chime WAV file."""
    if channels not in (1, 2):
        raise ValueError("channels must be 1 or 2.")
    if sample_rate < 8000 or sample_rate > 96000:
        raise ValueError("sample_rate must be between 8000 and 96000 Hz.")
    if not (0.0 <= amplitude <= 1.0):
        raise ValueError("amplitude must be between 0.0 and 1.0.")

    segments: list[dict[str, Any]]
    if notes:
        segments = notes
    else:
        segments = [
            {
                "freq_hz": freq_hz,
                "end_freq_hz": end_freq_hz,
                "duration_ms": duration_ms,
                "amplitude": amplitude,
                "waveform": waveform,
            }
        ]

    buffer: list[float] = []
    gap_frames = max(0, int(round(sample_rate * max(0.0, gap_ms) / 1000.0)))
    for seg_idx, note in enumerate(segments):
        start_f = float(note.get("freq_hz", freq_hz))
        stop_f_raw = note.get("end_freq_hz")
        stop_f = float(stop_f_raw) if stop_f_raw is not None else start_f
        seg_ms = float(note.get("duration_ms", duration_ms))
        seg_amp = float(note.get("amplitude", amplitude))
        seg_wave = str(note.get("waveform", waveform))
        if start_f <= 0.0 or stop_f <= 0.0:
            raise ValueError("Note frequencies must be positive.")
        if seg_ms <= 0.0:
            raise ValueError("Note duration_ms must be positive.")
        count = max(1, int(round(sample_rate * seg_ms / 1000.0)))
        phase = 0.0
        seg_samples: list[float] = []
        for idx in range(count):
            ratio = idx / max(1, count - 1)
            inst_freq = start_f + (stop_f - start_f) * ratio
            phase += 2.0 * math.pi * inst_freq / sample_rate
            seg_samples.append(seg_amp * _oscillator(seg_wave, phase))
        seg_samples = apply_fade(seg_samples, sample_rate, fade_in_ms, fade_out_ms)
        buffer.extend(seg_samples)
        if seg_idx < len(segments) - 1 and gap_frames > 0:
            buffer.extend([0.0] * gap_frames)

    channel_data = [list(buffer) for _ in range(channels)]
    meta = write_wav_pcm(output_path, channel_data, sample_rate=sample_rate, sample_width=2)
    meta["note_count"] = len(segments)
    meta["waveform"] = waveform
    return meta


def process_wav(
    input_path: str | Path,
    output_path: str | Path,
    mono: bool = False,
    remove_dc: bool = False,
    lowpass_hz: float | None = None,
    highpass_hz: float | None = None,
    fir_taps: int = 31,
    normalize_mode: str = "peak",
    target_peak_dbfs: float = -1.0,
    target_rms_dbfs: float = -18.0,
    fade_in_ms: float = 0.0,
    fade_out_ms: float = 0.0,
) -> dict[str, Any]:
    """Run a configurable DSP pipeline over an input WAV and write output WAV."""
    channel_data, sample_rate, _ = read_wav_pcm(input_path)
    steps: list[str] = []
    dc_removed: list[float] = []

    if mono and len(channel_data) > 1:
        channel_data = downmix_mono(channel_data)
        steps.append("mono_downmix")

    if remove_dc:
        channel_data, dc_removed = remove_dc_offset(channel_data)
        steps.append("remove_dc_offset")

    if highpass_hz is not None:
        hp_kernel = design_fir_kernel(sample_rate, float(highpass_hz), fir_taps, "highpass")
        channel_data = [apply_fir(ch, hp_kernel) for ch in channel_data]
        steps.append(f"fir_highpass_{highpass_hz}hz")

    if lowpass_hz is not None:
        lp_kernel = design_fir_kernel(sample_rate, float(lowpass_hz), fir_taps, "lowpass")
        channel_data = [apply_fir(ch, lp_kernel) for ch in channel_data]
        steps.append(f"fir_lowpass_{lowpass_hz}hz")

    gain_factor = 1.0
    if normalize_mode != "none":
        channel_data, gain_factor = normalize_gain(
            channel_data,
            mode=normalize_mode,
            target_peak_dbfs=target_peak_dbfs,
            target_rms_dbfs=target_rms_dbfs,
        )
        steps.append(f"normalize_{normalize_mode}")

    if fade_in_ms > 0.0 or fade_out_ms > 0.0:
        channel_data = [
            apply_fade(ch, sample_rate, fade_in_ms, fade_out_ms) for ch in channel_data
        ]
        steps.append("fade_envelope")

    meta = write_wav_pcm(output_path, channel_data, sample_rate=sample_rate, sample_width=2)
    meta["steps_applied"] = steps
    meta["gain_factor"] = gain_factor
    meta["dc_offsets_removed"] = dc_removed
    return meta


def analyze_wav(
    input_path: str | Path,
    clip_threshold: float = 0.999,
    silence_dbfs: float = -50.0,
) -> dict[str, Any]:
    """Compute acoustic and integrity metrics for a PCM WAV file."""
    channel_data, sample_rate, sample_width = read_wav_pcm(input_path)
    channels = len(channel_data)
    frames = len(channel_data[0]) if channels else 0
    flat = [s for ch in channel_data for s in ch]
    if not flat:
        raise ValueError("WAV file contains no audio samples.")

    peak = max(abs(s) for s in flat)
    rms = math.sqrt(sum(s * s for s in flat) / len(flat))
    peak_dbfs = _linear_to_dbfs(peak)
    rms_dbfs = _linear_to_dbfs(rms)
    crest_factor_db = round(peak_dbfs - rms_dbfs, 4) if rms > 0.0 else 0.0
    clipped_count = sum(1 for s in flat if abs(s) >= clip_threshold)
    silence_linear = _dbfs_to_linear(silence_dbfs)
    silent_count = sum(1 for s in flat if abs(s) <= silence_linear)
    dc_offsets = [round(sum(ch) / len(ch), 6) if ch else 0.0 for ch in channel_data]

    return {
        "input_path": str(input_path),
        "sample_rate": sample_rate,
        "sample_width_bits": sample_width * 8,
        "channels": channels,
        "frames": frames,
        "duration_ms": round(frames * 1000.0 / sample_rate, 3),
        "peak_linear": round(peak, 6),
        "peak_dbfs": peak_dbfs,
        "rms_linear": round(rms, 6),
        "rms_dbfs": rms_dbfs,
        "crest_factor_db": crest_factor_db,
        "dc_offsets": dc_offsets,
        "clipped_samples": clipped_count,
        "clip_ratio": round(clipped_count / len(flat), 6),
        "is_clipping": clipped_count > 0,
        "silence_ratio": round(silent_count / len(flat), 6),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for wav-dsp-lab."""
    args = arguments or {}
    if name == "synthesize_tone":
        return synthesize_tone(**args)
    if name == "process_wav":
        return process_wav(**args)
    if name == "analyze_wav":
        return analyze_wav(**args)
    if name == "design_fir_kernel":
        kernel = design_fir_kernel(**args)
        return {
            "num_taps": len(kernel),
            "kernel": [round(c, 8) for c in kernel],
            "dc_gain": round(sum(kernel), 8),
        }
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python WAV DSP & Tone Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
