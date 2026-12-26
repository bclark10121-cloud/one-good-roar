"""The ground to the west of campus (0.7.0): the new stadium, the arena and its lots, Kilby School and Greek Row.
bake_world.py and props.py read these. The pad of the stadium and the lots of Greek Row are in west.json."""
import json, math
from pathlib import Path

DATA = json.load(open(Path(__file__).resolve().parent / "west.json", encoding="utf8"))
STADIUM = DATA["stadium"]
OUTLINE = [tuple(p) for p in STADIUM["outline"]]
OUT_GROW = 4.0              # the ride goes this far past the stadium's outline
OUT_FREE = 3.0              # and no walk, lot or tree comes nearer than this
# five houses that the map names after real clubs. They keep a number and show no name: middle of the lot, id
ROW_HOUSES = [((-217.4, 236.8), "row_house_1"), ((-462.3, 247.7), "row_house_2"), ((-567.4, 245.2), "row_house_3"), ((-538.9, 230.4), "row_house_4"), ((-578.7, 317.4), "row_house_5")]
# the ride, 12 m past the middle of these streets. What they enclose is in too: Oakview Circle, Kilby School, the student centers
STREETS = [("Circular Road", (-349, -80), (-542, 67)), ("North Cedar Street", (-542, 67), (-233.9, 353.5)), ("West Irvine Avenue", (-116.8, 288.1), (-230, 355))]
LOBES = [
    # Pine Street's west walk, down the bank to the stadium
    [(-355, -165), (-452, -362), (-466, -369), (-468, -360), (-455, -337), (-446, -308), (-441.9, -296.1), (-429.4, -246.2), (-398.9, -213.2), (-384.1, -187.4), (-381, -170)],
    # the arena, its annex, Parking Lots P and O, down to the walk of Stewart Avenue
    [(-349, -80), (-343, -144), (-384.1, -187.4), (-431.4, -184.6), (-482.8, -132.1), (-540.7, -147.6), (-566, -184), (-581, -160.5), (-548, -92), (-538, -69), (-533, -48), (-571, -38), (-567, -16),
     (-557, 27), (-554, 36), (-545, 58), (-500, 60), (-400, -60)],
    # Greek Row: Larimore, North Locust, Campbell and North Cypress Street, and the lawn over to North Cedar Street
    [(-415, 170), (-440, 206), (-470, 204), (-503, 216), (-545, 210), (-588, 238), (-596, 262), (-602, 300), (-594, 340), (-560, 344), (-560, 374), (-530, 386), (-505, 376), (-446, 344), (-392, 316),
     (-380, 300), (-366, 262), (-392, 235)],
]


def _off(p, way, far):
    return (round(p[0] + way[0] * far, 2), round(p[1] + way[1] * far, 2))


def _gate(door, long, wide, count):
    """A wide paved way out of a gate, as walks side by side: a strip has three points across, so it stays under 6 m."""
    d = next(d for d in STADIUM["doors"] if d["id"] == door)
    way = d["out"]
    side, each = (-way[1], way[0]), wide / count
    return [("walk", each + 0.3, [_off(_off(d["mid"], side, each * (k - (count - 1) / 2)), way, s) for s in (0.0, long)]) for k in range(count)]


# ways of the old map that the stadium or its new roads changed: the map's number -> its line now
CHANGED = {
    444644585: [(-486.1, -122.3), (-534.3, -98.0)],
    444428078: [(-537.0, -110.2), (-522.1, -118.5), (-518.6, -118.1), (-503.5, -125.4)],
}
LOTS = {443666495: [(-533.3, -72.7), (-513.6, -82.8), (-519.0, -91.5), (-519.6, -92.4), (-473.4, -117.1), (-478.0, -126.5), (-490.0, -130.4), (-529.1, -111.1), (-527.0, -107.3), (-527.9, -105.1),
                    (-532.7, -104.9), (-535.9, -107.7), (-537.0, -110.2), (-538.4, -113.6), (-532.5, -116.4), (-561.6, -169.7), (-577.5, -160.4), (-533.3, -72.7)]}
WALK_ON = {"ruf_house": [(-451.5, 284.0)]}      # the lot this one meets lies farther south
# kind, width, line. The road goes from Pine Street along the arena to Parking Lot P, the old one lies under the stadium
WALKS = _gate("plaza", 16.0, 22.0, 4) + _gate("south", 36.0, 9.0, 2) + [
    ("road", 4.5, [(-486.1, -122.3), (-480.6, -121.4), (-474.4, -121.8), (-400.6, -159.2), (-390.0, -161.6), (-378.0, -155.5)]),
    ("walk", 2.0, [(-378.5, -190.6), (-372.7, -178.9)]),
] + [("walk", 2.0, [tuple(p) for p in h["walk"]] + WALK_ON.get(h["id"], [])) for h in DATA["houses"]] + [
    ("walk", 2.0, [(-500.66, 291.11), (-456.5, 291.0)]),
    ("walk", 2.0, [(-484.8, 251.9), (-486.6, 262.0), (-492.5, 280.0), (-500.66, 291.11)]),
]
# the baseball field (0.9.0): home plate, the way to third and to first. Its pad is level, so the lines and the dirt lie flat. The same numbers as data/ball_park.json
BALL = json.load(open(Path(__file__).resolve().parent.parent.parent / "data" / "ball_park.json", encoding="utf8"))


def ball(a, b):
    """a meters along the third base line and b meters along the first base line, as world x, z."""
    h, u, v = BALL["home"], BALL["third"], BALL["first"]
    return (round(h[0] + u[0] * a + v[0] * b, 2), round(h[1] + u[1] * a + v[1] * b, 2))


BALL_PAD = [ball(*p) for p in BALL["pad"]["shape"]]
LOBES += [BALL_PAD, BALL["way_in"]]       # the field, and the way to it from Parking Lot P round the west of the stadium
FELLED = [(-560.8, 311.4),                  # an oak that hid the front of a house on Greek Row
          (-646.2, -311.2), (-655.9, -294.4), (-651.8, -245.0), (-576.0, -208.0),      # on the baseball field, its bank and the way in
          (-398.6, 59.6), (-405.9, 42.7),                                              # at the greenhouse
          (-197.7, -126.8)]                                                            # in front of the glass of Harrison Hall
TREES = 26
LAWN_TREES = [(-520.5, 272.5, 0, 1.0), (-527.0, 290.0, 0, 1.1), (-517.0, 304.5, 2, 0.75), (-508.0, 325.0, 0, 1.05), (-487.5, 318.0, 1, 0.9), (-470.5, 300.5, 0, 1.0), (-474.0, 276.0, 0, 0.95)]


def in_front(p, front, yaw, long, wide):
    """p lies up to `long` in front of a door, within `wide` of its middle line. yaw in degrees."""
    a = math.radians(yaw)
    x, z = p[0] - front[0], p[1] - front[1]
    return -1 < x * math.sin(a) + z * math.cos(a) < long and abs(x * math.cos(a) - z * math.sin(a)) < wide
