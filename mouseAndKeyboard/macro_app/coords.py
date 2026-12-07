"""화면 좌표를 창 안 좌표로 바꾼다."""


def screen_to_local(x: int, y: int, origin_x: int, origin_y: int) -> tuple[int, int]:
    return int(x) - int(origin_x), int(y) - int(origin_y)
