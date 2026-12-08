"""分词。"""

from __future__ import annotations

import re
import unicodedata

#: 分词规则变了，索引缓存必须失效。
TOKENIZER_VERSION = "tokenizer-3"

#: 连续英文/数字算一个词，连续汉字按二元组切。
_TERM = re.compile(r"[a-z0-9]+|[\u3400-\u4dbf\u4e00-\u9fff]+")

#: 中文里几乎不携带信息的字。只用在“查询覆盖率”上，索引照常保留全部词。
STOP_CHARS = frozenset("的了吗呢是在有和与及或就都也还把被给对从向于个些这那哪什么怎样如何多少几请帮我你他它可以能要想会一下少吧啊呀们么样过得着为所")
STOP_WORDS = frozenset("the a an of to in is are and or for on at it this that how what".split())


def normalise(text: str) -> str:
    """全角转半角、统一大小写，比较与分词都走这一层。"""
    return unicodedata.normalize("NFKC", text or "").lower()


def tokenize(text: str) -> list[str]:
    """中文按二元组、英文数字按整词切分，直接喂给 BM25。

    中文正文没有空格，按空白切会把整句变成一个 token，除了完全相同的句子
    什么都匹配不上；二元组能让“退款”这样的词在长句里也被命中。
    """
    tokens: list[str] = []
    for match in _TERM.finditer(normalise(text)):
        term = match.group(0)
        if term.isascii():
            tokens.append(term)
        elif len(term) == 1:
            tokens.append(term)
        else:
            tokens.extend(term[index : index + 2] for index in range(len(term) - 1))
    return tokens


def content_tokens(text: str) -> list[str]:
    """去掉虚词之后的查询词，用来算“这个问题被文档覆盖了多少”。"""
    kept = []
    for token in tokenize(text):
        if token in STOP_WORDS:
            continue
        if all(char in STOP_CHARS for char in token):
            continue
        kept.append(token)
    return kept
