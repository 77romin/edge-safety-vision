# 샘플 영상 출처

데모와 스트리밍 테스트에 쓰는 영상. 모두 Pexels 무료 영상이며, 파일은 용량 때문에 레포에 넣지 않는다 (`samples/`는 gitignore).

| 파일 | 내용 | 고른 이유 | 출처 |
|---|---|---|---|
| `samples/site1.mp4` | 자재 야적장의 작업자 4~5명. 안전모 착용자와 미착용자(모자)가 함께 나옴 | 착용·미착용 혼재. 이벤트 발생 확인용 | [Pexels 30331740](https://www.pexels.com/video/construction-workers-collaborating-on-site-30331740/) (aksinfo7 universe) |
| `samples/site2.mp4` | 벽돌 담을 쌓는 작업자 2명. 안전모 없이 모자만 착용 | 전원 미착용. 모자를 안전모로 오인하는지 확인용 | [Pexels 11355903](https://www.pexels.com/video/men-working-on-construction-11355903/) (khanhhoangminh) |
| `samples/site3.mp4` | 주황 조끼와 안전모를 쓴 작업자들, 근접 촬영 | 전원 착용. 헛알람이 안 나는지 확인용 | [Pexels 19832500](https://www.pexels.com/video/a-group-of-men-in-orange-vests-and-hard-hats-working-on-a-construction-site-19832500/) (CP Khanal) |

내용 설명은 대표 장면 한 컷을 보고 적은 것이다. 전체 구간은 실행해 보며 확인한다.

## 추가 학습용 영상 (안전모가 나오지 않는 작업 영상)

`data/pseudo_label.py`로 미착용(head) 학습 데이터를 만드는 데 쓴다. 모두 Pexels 무료 영상. 파일은 `caps_videos/`에 두며 레포에 넣지 않는다.
대표 장면 한 컷으로 고른 것이라, 영상 전체에 안전모가 없는지는 `pseudo_preview` 이미지로 다시 확인한다.

| Pexels ID | 대표 장면 | 머리 |
|---|---|---|
| [6685039](https://www.pexels.com/video/mechanic-wearing-blue-cap-repairing-the-car-6685039/) | 차량 하부를 정비하는 정비사 | 파란 야구모자 |
| [7480739](https://www.pexels.com/video/a-man-working-while-wearing-a-beanie-7480739/) | 목공 작업장에서 작업하는 사람 | 빨간 비니 |
| [7480740](https://www.pexels.com/video/a-back-view-of-a-man-working-7480740/) | 같은 작업장, 뒷모습 | 빨간 비니 |
| [4280920](https://www.pexels.com/video/men-in-the-warehouse-having-a-discussion-4280920/) | 창고에서 이야기하는 세 사람, 위에서 내려다본 구도 | 빨간 야구모자, 비니, 맨머리 |
| [5043690](https://www.pexels.com/video/video-of-man-carrying-parcels-5043690/) | 상자를 나르는 사람 | 검은 야구모자 |
| [31007049](https://www.pexels.com/video/textile-factory-worker-operating-machine-31007049/) | 섬유 공장에서 기계를 다루는 작업자 | 위생모(헤어넷) |
| [40195934](https://www.pexels.com/video/skilled-mechanic-working-inside-industrial-workshop-40195934/) | 산업 작업장의 정비사 | 회색 야구모자 |
| [34572325](https://www.pexels.com/video/focused-worker-in-green-shirt-indoors-34572325/) | 실내에서 작업하는 사람, 근접 | 어두운 야구모자 |
