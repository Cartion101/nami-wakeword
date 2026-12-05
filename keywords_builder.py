# -*- coding: utf-8 -*-
"""把中文唤醒词转成 sherpa-onnx KWS 的拼音 token 行。"""
import os

from pypinyin import Style, pinyin

WAKE_WORDS_ATTR = set()

INITS = ["zh", "ch", "sh", "b", "p", "m", "f", "d", "t", "n", "l", "g", "k", "h",
         "j", "q", "x", "r", "z", "c", "s", "y", "w"]

# 固定命令词（与 keywords.txt 一致）
COMMANDS = [
    ("x ià y ī sh ǒu", "下一首"),
    ("sh àng y ī sh ǒu", "上一首"),
    ("z àn t íng", "暂停"),
    ("j ì x ù", "继续"),
    ("b ō f àng", "播放"),
    ("q iē g ē", "切歌"),
    ("h uàn y ī sh ǒu", "换一首"),
    ("t íng y ī x ià", "停一下"),
    ("j ì x ù f àng", "继续放"),
]


def _split_syllable(s):
    for ini in INITS:
        if s.startswith(ini) and len(s) > len(ini):
            return ini, s[len(ini):]
    return "", s


def word_to_tokens(word, token_set):
    seq = []
    for item in pinyin(word, style=Style.TONE, errors="ignore"):
        syl = item[0].strip() if item else ""
        if not syl:
            return None
        ini, fin = _split_syllable(syl)
        parts = [p for p in (ini, fin) if p]
        if any(p not in token_set for p in parts):
            return None
        seq.extend(parts)
    return seq or None


def build(wake_words, tokens_path, out_path):
    if not os.path.exists(tokens_path):
        return False, []
    token_set = set()
    with open(tokens_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                token_set.add(line.split()[0])
    lines, ok_words = [], []
    for w in wake_words:
        w = str(w).strip()
        if not w:
            continue
        seq = word_to_tokens(w, token_set)
        if not seq:
            continue
        lines.append(" ".join(seq) + " @" + w)
        ok_words.append(w)
    for seq, text in COMMANDS:
        lines.append(seq + " @" + text)
    if not lines:
        return False, []
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return True, ok_words
