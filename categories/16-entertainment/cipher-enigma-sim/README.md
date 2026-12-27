# Historical Rotor-Machine Educational Lab / 历史转子机原理教学与仿真实验室

Pure Python 3.12 standard-library MCP plugin (`superai-cipher-enigma-sim`) simulating a historical 3-rotor Enigma M3 machine strictly for computer-science education, cryptography history lessons, and puzzle design.

纯 Python 3.12 标准库实现的历史三转子恩尼格玛（Enigma M3）教学仿真 MCP 插件，演示接线板、环位偏移、反射器自反性（对称加密/解密）以及经典的“双步进（double-stepping）”机械异常。

## Tools / 工具列表

- `list_hardware`: Inspect historical rotors I–V and reflectors UKW-B/UKW-C with wiring permutations, notch letters, and involution self-checks.
- `run_enigma`: Run text through a 3-rotor setup (rotor order, reflector, ring settings, initial positions, plugboard pairs) with optional per-character signal path tracing.
- `verify_reciprocity`: Confirm `E(E(m)) == m`, zero self-encryption (`E(x) != x`), and report any double-stepping events triggered across the message.
- `compare_settings`: Measure key-sensitivity (Hamming distance, divergence ratio, and index of coincidence) when perturbing position, ring, plugboard, or rotor order.

## CLI Usage / 命令行用法

```bash
python -m src.cipher_enigma_sim --list-tools
python -m src.cipher_enigma_sim --tool list_hardware --args '{}'
python -m src.cipher_enigma_sim --tool run_enigma --args '{"text": "HELLOWORLD", "rotors": ["I", "II", "III"], "positions": "AAA", "plugboard": ["AB", "CD"]}'
python -m src.cipher_enigma_sim --tool verify_reciprocity --args '{"text": "TESTMESSAGE", "positions": "ADU"}'
python -m src.cipher_enigma_sim --tool compare_settings --args '{"text": "HISTORICALROTORLAB"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
