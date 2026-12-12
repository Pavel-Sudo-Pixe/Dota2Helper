import mss
import cv2
import numpy as np
import math

from config import (
    ALL_CAMPS,
    MINIMAP_LEFT,
    MINIMAP_TOP,
    MINIMAP_WIDTH,
    MINIMAP_HEIGHT,
)

HERO = "Meepo"
LEVEL = 1

sct = mss.mss()
center_x = MINIMAP_WIDTH // 2
center_y = MINIMAP_HEIGHT // 2

# Координаты сняты по красным линиям со скриншота 353 x 353.
REFERENCE_WIDTH = 353
REFERENCE_HEIGHT = 353

EXCLUDED_POLYGONS_REFERENCE = [
    # Свет / Radiant: красная диагональ и граница снизу слева.
    [
        (0, 222),
        (20, 226),
        (48, 232),
        (78, 238),
        (105, 243),
        (124, 247),
        (128, 266),
        (129, 294),
        (131, 325),
        (133, 353),
        (0, 353),
    ],

    # Тьма / Dire: красная граница сверху справа.
    [
        (259, 0),
        (262, 43),
        (264, 75),
        (267, 94),
        (273, 108),
        (286, 121),
        (301, 129),
        (326, 133),
        (353, 135),
        (353, 0),
    ],
]

# Масштабируем координаты скриншота под размер захваченной миникарты.
EXCLUDED_POLYGONS = [
    np.array(
        [
            (
                round(x * MINIMAP_WIDTH / REFERENCE_WIDTH),
                round(y * MINIMAP_HEIGHT / REFERENCE_HEIGHT),
            )
            for x, y in polygon
        ],
        dtype=np.int32,
    )
    for polygon in EXCLUDED_POLYGONS_REFERENCE
]

# Показывать границы исключённых областей поверх оверлея.
SHOW_MASK_BORDERS = True


def make_detection_image(img_bgr):
    """Закрывает HG только на копии изображения для распознавания."""
    result = img_bgr.copy()
    mask = np.full(img_bgr.shape[:2], 255, dtype=np.uint8)

    for polygon in EXCLUDED_POLYGONS:
        cv2.fillPoly(mask, [polygon], 0)

    result[mask == 0] = 0
    return result


def is_excluded_point(point):
    """Проверяет, находится ли точка внутри исключённой области."""
    x, y = point

    for polygon in EXCLUDED_POLYGONS:
        if cv2.pointPolygonTest(
            polygon,
            (float(x), float(y)),
            False,
        ) >= 0:
            return True

    return False


def find_hero_pos(img_bgr):
    """Ищет героя на переданном кадре."""
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)

    mask_green = cv2.inRange(
        hsv,
        np.array([35, 150, 150]),
        np.array([85, 255, 255]),
    )

    contours, _ = cv2.findContours(
        mask_green,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )

    best_pos = None
    max_area = 0

    for contour in contours:
        area = cv2.contourArea(contour)

        if not 10 < area < 200:
            continue

        moments = cv2.moments(contour)
        if moments["m00"] == 0:
            continue

        cx = int(moments["m10"] / moments["m00"])
        cy = int(moments["m01"] / moments["m00"])

        if is_excluded_point((cx, cy)):
            continue

        y1 = max(0, cy - 15)
        y2 = min(img_bgr.shape[0], cy + 15)
        x1 = max(0, cx - 15)
        x2 = min(img_bgr.shape[1], cx + 15)

        if y2 <= y1 or x2 <= x1:
            continue

        roi = hsv[y1:y2, x1:x2]

        mask_white = cv2.inRange(
            roi,
            np.array([0, 0, 200]),
            np.array([180, 50, 255]),
        )

        if cv2.countNonZero(mask_white) > 5 and area > max_area:
            max_area = area
            best_pos = (cx, cy)

    return best_pos


def find_camps_visual(img_bgr):
    """Ищет жёлтые/коричневые треугольники вне исключённых областей."""
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)

    mask_yellow = cv2.inRange(
        hsv,
        np.array([10, 70, 50]),
        np.array([45, 255, 255]),
    )

    contours, _ = cv2.findContours(
        mask_yellow,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )

    camps = []

    for contour in contours:
        area = cv2.contourArea(contour)

        if not 8 < area < 300:
            continue

        approx = cv2.approxPolyDP(
            contour,
            0.04 * cv2.arcLength(contour, True),
            True,
        )

        if not 3 <= len(approx) <= 5:
            continue

        moments = cv2.moments(contour)
        if moments["m00"] == 0:
            continue

        cx = int(moments["m10"] / moments["m00"])
        cy = int(moments["m01"] / moments["m00"])

        if is_excluded_point((cx, cy)):
            continue

        camp_type = "EASY"
        if area > 50:
            camp_type = "MEDIUM"
        if area > 100:
            camp_type = "HARD"

        camps.append({
            "pos": (cx, cy),
            "type": camp_type,
            "dist": 0,
        })

    return camps


def find_enemy_creeps(img_bgr):
    """Ищет красные точки вне исключённых областей."""
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)

    mask = cv2.inRange(
        hsv,
        np.array([0, 150, 100]),
        np.array([10, 255, 255]),
    ) + cv2.inRange(
        hsv,
        np.array([170, 150, 100]),
        np.array([180, 255, 255]),
    )

    contours, _ = cv2.findContours(
        mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )

    result = []

    for contour in contours:
        area = cv2.contourArea(contour)

        if not 5 < area < 60:
            continue

        moments = cv2.moments(contour)
        if moments["m00"] == 0:
            continue

        x = int(moments["m10"] / moments["m00"])
        y = int(moments["m01"] / moments["m00"])

        if is_excluded_point((x, y)):
            continue

        # Фильтр области Рошана из исходного кода.
        if 100 < x < 200 and 100 < y < 200:
            continue

        result.append((x, y))

    return result


while True:
    img_bgr = np.array(
        sct.grab({
            "left": MINIMAP_LEFT,
            "top": MINIMAP_TOP,
            "width": MINIMAP_WIDTH,
            "height": MINIMAP_HEIGHT,
        })
    )[:, :, :3].copy()

    # Маска используется для детекторов, но не для отображения миникарты.
    detect_img = make_detection_image(img_bgr)

    hero_pos = find_hero_pos(detect_img)
    hx, hy = hero_pos if hero_pos else (center_x, center_y)

    # Кемпы из конфига с исключением позиций внутри HG.
    camps = []

    for camp in ALL_CAMPS:
        if camp["type"] == "HARD" and LEVEL < 15:
            continue
        if camp["type"] == "MEDIUM" and LEVEL < 6:
            continue

        local_x = camp["pos"][0] - MINIMAP_LEFT
        local_y = camp["pos"][1] - MINIMAP_TOP
        local_pos = (local_x, local_y)

        if is_excluded_point(local_pos):
            continue

        camps.append({
            "pos": local_pos,
            "type": camp["type"],
            "dist": 0,
        })

    # Визуально найденные кемпы.
    visual_camps = find_camps_visual(detect_img)

    for visual_camp in visual_camps:
        if visual_camp["type"] == "HARD" and LEVEL < 15:
            continue
        if visual_camp["type"] == "MEDIUM" and LEVEL < 6:
            continue

        is_duplicate = False

        for camp in camps:
            distance = math.hypot(
                camp["pos"][0] - visual_camp["pos"][0],
                camp["pos"][1] - visual_camp["pos"][1],
            )

            if distance < 15:
                is_duplicate = True
                break

        if not is_duplicate:
            camps.append(visual_camp)

    # Расстояние от героя до кемпов.
    for camp in camps:
        camp["dist"] = math.hypot(
            hx - camp["pos"][0],
            hy - camp["pos"][1],
        )

    available_camps = [
        camp for camp in camps
        if camp["dist"] < 200
    ]
    available_camps.sort(key=lambda camp: camp["dist"])

    # Вражеские крипы распознаются на замаскированном кадре.
    enemies = find_enemy_creeps(detect_img)
    enemies.sort(
        key=lambda enemy: math.hypot(
            hx - enemy[0],
            hy - enemy[1],
        )
    )

    enemy_on_lane = None

    if enemies:
        nearest_distance = math.hypot(
            hx - enemies[0][0],
            hy - enemies[0][1],
        )

        if nearest_distance < 150:
            enemy_on_lane = enemies[0]

    # Отрисовка выполняется на исходном кадре — без применения маски.
    if hero_pos:
        cv2.circle(img_bgr, (hx, hy), 15, (0, 255, 0), 2)
        cv2.putText(
            img_bgr,
            "HERO",
            (hx + 15, hy),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 255, 0),
            2,
        )
    else:
        cv2.circle(img_bgr, (hx, hy), 5, (128, 128, 128), -1)

    for enemy in enemies:
        cv2.circle(img_bgr, enemy, 5, (0, 0, 255), -1)

        if enemy == enemy_on_lane:
            cv2.circle(img_bgr, enemy, 10, (0, 100, 255), 2)

    clone_keys = ["2", "3", "4"]
    target_index = 0

    if enemy_on_lane:
        cv2.line(
            img_bgr,
            (hx, hy),
            enemy_on_lane,
            (0, 100, 255),
            2,
        )
        cv2.putText(
            img_bgr,
            "LANE",
            (enemy_on_lane[0] + 10, enemy_on_lane[1]),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.4,
            (0, 100, 255),
            1,
        )
        target_index = 1

    for i, camp in enumerate(available_camps[:3 - target_index]):
        key = clone_keys[target_index + i]
        cx, cy = camp["pos"]

        if camp["type"] == "EASY":
            color = (0, 255, 255)
        elif camp["type"] == "MEDIUM":
            color = (0, 165, 255)
        else:
            color = (0, 0, 255)

        cv2.circle(img_bgr, (cx, cy), 8, color, 2)
        cv2.line(img_bgr, (hx, hy), (cx, cy), color, 1)
        cv2.putText(
            img_bgr,
            f"{key}:{int(camp['dist'])}",
            (cx + 10, cy),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.4,
            color,
            1,
        )

    if SHOW_MASK_BORDERS:
        cv2.polylines(
            img_bgr,
            EXCLUDED_POLYGONS,
            isClosed=True,
            color=(255, 0, 255),
            thickness=1,
        )

    status = (
        f"Hero: {'OK' if hero_pos else 'LOST'} | "
        f"Camps: {len(available_camps)} | "
        f"Enemies: {len(enemies)}"
    )

    cv2.putText(
        img_bgr,
        status,
        (10, 20),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.4,
        (255, 255, 255),
        1,
    )

    cv2.imshow("Farm Test v2 - Q to Exit", img_bgr)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cv2.destroyAllWindows()
