import numpy as np
import pytest

from detector import Detector, letterbox, nms, postprocess, scale_boxes
from fake_onnx import build


def test_letterbox_keeps_ratio_and_pads_gray():
    img = np.full((1080, 1920, 3), 255, np.uint8)
    out = letterbox(img)
    assert out.shape == (640, 640, 3)
    assert out[0, 0].tolist() == [114, 114, 114]      # 위쪽 여백
    assert out[320, 320].tolist() == [255, 255, 255]  # 가운데는 원본
    assert (out[:, :, 0] == 255).sum() == 640 * 360   # 1920x1080 → 640x360


def test_nms_drops_overlapping_lower_score():
    boxes = np.array([[0, 0, 100, 100], [5, 5, 105, 105], [300, 300, 400, 400]], np.float32)
    keep = nms(boxes, np.array([0.9, 0.8, 0.7], np.float32), 0.7)
    assert keep.tolist() == [0, 2]


def test_postprocess_is_class_aware():
    # 같은 자리의 helmet 박스와 head 박스는 서로를 지우지 않는다
    out = np.zeros((1, 6, 10), np.float32)
    out[0, :, 0] = [100, 100, 50, 50, 0.9, 0.0]
    out[0, :, 1] = [100, 100, 50, 50, 0.0, 0.8]
    out[0, :, 2] = [101, 100, 50, 50, 0.6, 0.0]   # 첫 박스와 겹치는 helmet → 제거
    boxes, scores, cls = postprocess(out, 0.1)
    assert sorted(zip(cls.tolist(), [round(float(s), 1) for s in scores])) == [(0, 0.9), (1, 0.8)]
    assert boxes[0].tolist() == [75, 75, 125, 125]


def test_postprocess_empty():
    boxes, scores, cls = postprocess(np.zeros((1, 6, 10), np.float32), 0.1)
    assert boxes.shape == (0, 4) and len(scores) == 0


def test_scale_boxes_roundtrip_1080p():
    # 1920x1080 → 배율 1/3, 위아래 여백 140
    b = scale_boxes(np.array([[100, 240, 200, 340]], np.float32), (640, 640), (1080, 1920))
    assert b[0].tolist() == pytest.approx([300, 300, 600, 600])


@pytest.fixture
def det(tmp_path):
    path = build(tmp_path / "fake.onnx", [
        (320, 320, 64, 64, 0.90, 0.02),   # helmet, 통과
        (100, 300, 30, 30, 0.01, 0.15),   # head 0.15 → head 임계값 0.10 통과
        (500, 300, 30, 30, 0.20, 0.01),   # helmet 0.20 → helmet 임계값 0.25 미달
        (322, 320, 64, 64, 0.50, 0.02),   # 첫 박스와 겹침 → NMS로 제거
    ])
    return Detector(path)


def test_detector_end_to_end(det):
    dets = det.detect(np.zeros((1080, 1920, 3), np.uint8))
    assert det.names == {0: "helmet", 1: "head"}
    assert [(d[0], d[2]) for d in dets] == [("helmet", 0.9), ("head", 0.15)]
    assert dets[0][1] == pytest.approx([864, 444, 1056, 636], abs=0.2)  # (320±32 - 여백) × 3
    assert set(det.timing) == {"pre", "infer", "post"}


def test_detector_custom_thresholds(tmp_path):
    path = build(tmp_path / "fake.onnx", [(100, 300, 30, 30, 0.01, 0.15)])
    assert Detector(path, conf={"head": 0.5}).detect(np.zeros((640, 640, 3), np.uint8)) == []
