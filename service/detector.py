"""ONNX Runtime만으로 도는 탐지기. PyTorch·ultralytics 없이 numpy와 OpenCV만 쓴다.

엣지 런타임 이미지에 학습 프레임워크를 넣지 않기 위한 것이다.
전처리·후처리는 ultralytics의 ONNX 추론 경로와 같은 결과가 나오도록 맞췄고,
실제로 같은지는 tools/check_parity.py로 확인한다.
"""
import ast
import os
import time
from pathlib import Path

import cv2
import numpy as np

DEFAULT_NAMES = {0: "helmet", 1: "head"}
DEFAULT_CONF = {"head": 0.10, "helmet": 0.25}  # E03에서 정한 운영 임계값
MAX_WH = 7680  # 클래스별 NMS용 좌표 오프셋
# ultralytics 8.4의 predict 기본값과 맞춘다 (val은 IoU 0.7, 300개를 쓴다)
PREDICT_IOU = 0.5
PREDICT_MAX_DET = 1000


def letterbox(img, size=(640, 640), pad=114):
    """비율을 유지해 size(높이, 너비) 안에 넣고 남는 곳을 회색으로 채운다."""
    h0, w0 = img.shape[:2]
    H, W = size
    r = min(H / h0, W / w0)
    nw, nh = round(w0 * r), round(h0 * r)
    dw, dh = (W - nw) / 2, (H - nh) / 2
    if (w0, h0) != (nw, nh):
        img = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
    top, bottom = round(dh - 0.1), round(dh + 0.1)
    left, right = round(dw - 0.1), round(dw + 0.1)
    return cv2.copyMakeBorder(img, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(pad, pad, pad))


def nms(boxes, scores, iou_thres):
    """겹침(IoU)이 iou_thres를 넘는 박스들 중 점수가 가장 높은 것만 남긴다. 남길 인덱스를 점수순으로 반환."""
    x1, y1, x2, y2 = boxes.T
    areas = (x2 - x1) * (y2 - y1)
    order = scores.argsort()[::-1]
    keep = []
    while order.size:
        i, rest = order[0], order[1:]
        keep.append(i)
        iw = np.clip(np.minimum(x2[i], x2[rest]) - np.maximum(x1[i], x1[rest]), 0, None)
        ih = np.clip(np.minimum(y2[i], y2[rest]) - np.maximum(y1[i], y1[rest]), 0, None)
        inter = iw * ih
        iou = inter / (areas[i] + areas[rest] - inter + 1e-9)
        order = rest[iou <= iou_thres]
    return np.array(keep, dtype=int)


def postprocess(out, conf_min, iou_thres=PREDICT_IOU, max_det=PREDICT_MAX_DET):
    """모델 출력 (1, 4+클래스 수, N) → (박스 xyxy, 점수, 클래스 번호). 좌표는 모델 입력(640) 기준."""
    p = out[0]
    if p.shape[0] < p.shape[1]:  # (4+nc, N) → (N, 4+nc)
        p = p.T
    cls_ids = p[:, 4:].argmax(1)
    scores = p[np.arange(len(p)), 4 + cls_ids]
    m = scores > conf_min
    p, scores, cls_ids = p[m], scores[m], cls_ids[m]
    if not len(p):
        return np.zeros((0, 4), np.float32), scores, cls_ids
    cx, cy, w, h = p[:, 0], p[:, 1], p[:, 2], p[:, 3]
    boxes = np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], 1)
    # 클래스마다 좌표를 멀리 띄워 놓으면 NMS 한 번으로 클래스별 NMS가 된다
    keep = nms(boxes + cls_ids[:, None] * MAX_WH, scores, iou_thres)[:max_det]
    return boxes[keep], scores[keep], cls_ids[keep]


def scale_boxes(boxes, size, orig_shape):
    """모델 입력(640) 좌표의 박스를 원본 이미지 좌표로 되돌린다. orig_shape: (높이, 너비)"""
    H, W = size
    h0, w0 = orig_shape
    gain = min(H / h0, W / w0)
    pad_x = round((W - w0 * gain) / 2 - 0.1)
    pad_y = round((H - h0 * gain) / 2 - 0.1)
    boxes = boxes.copy()
    boxes[:, [0, 2]] = np.clip((boxes[:, [0, 2]] - pad_x) / gain, 0, w0)
    boxes[:, [1, 3]] = np.clip((boxes[:, [1, 3]] - pad_y) / gain, 0, h0)
    return boxes


class Detector:
    def __init__(self, weights, conf=None, iou=PREDICT_IOU, providers=None, threads=None, spin=None):
        """threads: 추론에 쓸 CPU 스레드 수 (0이면 ONNX Runtime 기본값 = 코어 전부). 안 주면 환경 변수 ORT_THREADS.
        spin: 일이 없을 때도 스레드가 CPU를 쥐고 기다릴지. 안 주면 환경 변수 ORT_SPIN (기본 1 = ONNX Runtime 기본 동작).
        코어를 나눠 쓰는 환경(컨테이너, 엣지 장치)에서는 스레드 수를 제한해야 한다. 근거는 docs/experiments.md E09."""
        import onnxruntime as ort

        threads = int(os.getenv("ORT_THREADS", "0")) if threads is None else threads
        spin = os.getenv("ORT_SPIN", "1") != "0" if spin is None else spin
        so = ort.SessionOptions()
        if threads > 0:
            so.intra_op_num_threads = threads
        if not spin:
            so.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.threads, self.spin = threads, spin
        avail = ort.get_available_providers()
        self.providers = providers or [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in avail]
        self.sess = ort.InferenceSession(str(weights), sess_options=so, providers=self.providers)
        inp = self.sess.get_inputs()[0]
        self.input_name = inp.name
        self.dtype = np.float16 if "float16" in inp.type else np.float32
        h, w = inp.shape[2], inp.shape[3]
        self.size = (h if isinstance(h, int) else 640, w if isinstance(w, int) else 640)
        self.names = self._read_names()
        self.conf = {**DEFAULT_CONF, **(conf or {})}
        self.iou = iou
        self.model = Path(weights).name
        self.timing = {"pre": 0.0, "infer": 0.0, "post": 0.0}  # 마지막 detect()의 단계별 시간 (ms)

    def _read_names(self):
        """ultralytics가 ONNX에 적어 둔 클래스 이름표를 읽는다. 없으면 이 프로젝트의 기본값."""
        raw = self.sess.get_modelmeta().custom_metadata_map.get("names")
        try:
            names = ast.literal_eval(raw) if raw else None
        except (ValueError, SyntaxError):
            names = None
        return {int(k): str(v) for k, v in names.items()} if isinstance(names, dict) else dict(DEFAULT_NAMES)

    def detect(self, img):
        """BGR 이미지 한 장 → [(이름, [x1, y1, x2, y2], 점수), ...]. 좌표는 원본 픽셀 기준."""
        t0 = time.perf_counter()
        x = letterbox(img, self.size)[:, :, ::-1].transpose(2, 0, 1)[None]
        x = np.ascontiguousarray(x, dtype=self.dtype) / self.dtype(255)
        t1 = time.perf_counter()
        out = self.sess.run(None, {self.input_name: x})[0]
        t2 = time.perf_counter()
        conf_min = min(self.conf.values())
        boxes, scores, cls_ids = postprocess(out.astype(np.float32), conf_min, self.iou)
        boxes = scale_boxes(boxes, self.size, img.shape[:2])
        dets = []
        for b, s, c in zip(boxes, scores, cls_ids):
            name = self.names.get(int(c), str(int(c)))
            if s >= self.conf.get(name, conf_min):
                dets.append((name, [round(float(v), 1) for v in b], round(float(s), 3)))
        t3 = time.perf_counter()
        self.timing = {"pre": (t1 - t0) * 1000, "infer": (t2 - t1) * 1000, "post": (t3 - t2) * 1000}
        return dets
