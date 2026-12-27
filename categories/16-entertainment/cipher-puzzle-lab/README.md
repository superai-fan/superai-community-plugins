# Classical Cipher & Educational Puzzle Studio (`cipher-puzzle-lab`)

**经典密码学谜题与教学工坊** — Zero-dependency pure Python 3.12 MCP plugin for encoding/decoding historical classroom ciphers (Caesar, Vigenere, Atbash, Rail Fence, Playfair), running letter frequency analysis & Index of Coincidence, breaking Caesar via chi-squared scoring, and generating graded puzzle hint ladders.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `transform_cipher` | Encode or decode text with Caesar, Vigenere, Atbash, Rail Fence, or Playfair. | 使用凯撒、维吉尼亚、埃特巴什、栅栏或波莱费尔进行加解密。 |
| `analyze_frequency` | Compute letter frequencies, ASCII bar chart, Index of Coincidence, and top n-grams. | 计算字母频率、ASCII 直方图、重合指数与高频二元组合。 |
| `crack_caesar` | Rank all 26 Caesar shifts using English chi-squared fitness and return top guesses. | 使用英文卡方统计对 26 种凯撒位移打分并给出候选明文。 |
| `generate_cipher_puzzle` | Package a plaintext into an educational puzzle card with progressive hint ladder. | 将明文打包为带分级提示阶梯的密码学谜题卡片。 |

## CLI Usage / 命令行用法

```bash
python -m src.cipher_puzzle_lab --list-tools
python -m src.cipher_puzzle_lab --tool transform_cipher --args '{"cipher": "caesar", "mode": "encode", "text": "Meet at dawn", "key": 3}'
python -m src.cipher_puzzle_lab --tool crack_caesar --args '{"ciphertext": "Phhw dw gdzq"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
