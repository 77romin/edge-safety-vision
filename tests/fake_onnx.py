"""테스트용 가짜 ONNX 모델을 만든다. 입력과 무관하게 정해 둔 출력을 그대로 내놓는다.

실제 가중치 없이도(예: CI) 탐지기의 전처리·후처리·좌표 변환을 끝까지 검사하기 위한 것이다.
onnx 패키지 없이 protobuf 바이트를 직접 쓴다.
"""
import numpy as np


def _varint(n):
    out = bytearray()
    while True:
        b, n = n & 0x7F, n >> 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _len(num, data):
    return _varint(num << 3 | 2) + _varint(len(data)) + data


def _int(num, v):
    return _varint(num << 3) + _varint(v)


def _str(num, s):
    return _len(num, s.encode())


def _value_info(name, dims):
    shape = b"".join(_len(1, _int(1, d)) for d in dims)
    return _str(1, name) + _len(2, _len(1, _int(1, 1) + _len(2, shape)))  # elem_type 1 = float32


def build(path, boxes, n=8400, names="{0: 'helmet', 1: 'head'}"):
    """boxes: [(cx, cy, w, h, helmet 점수, head 점수), ...] (640 입력 좌표). 나머지 칸은 0."""
    out = np.zeros((1, 6, n), np.float32)
    for i, b in enumerate(boxes):
        out[0, :, i] = b
    init = b"".join(_int(1, d) for d in out.shape) + _int(2, 1) + _str(8, "const") + _len(9, out.tobytes())
    node = _str(1, "const") + _str(2, "output0") + _str(4, "Identity")
    graph = (_len(1, node) + _str(2, "fake") + _len(5, init)
             + _len(11, _value_info("images", (1, 3, 640, 640))) + _len(12, _value_info("output0", out.shape)))
    model = _int(1, 8) + _len(7, graph) + _len(8, _int(2, 13)) + _len(14, _str(1, "names") + _str(2, names))
    with open(path, "wb") as f:
        f.write(model)
    return path
