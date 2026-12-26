extends "res://tools/map/bake_grinds.gd"
## Finds a place for each of the ten wooden ramps (Q1, 0.10.0) near a wish, with free ground before and after. Writes data/ramps.json.
##   godot --headless --path . -s res://tools/map/bake_ramps.gd [-- dry]
## A ramp stands on a lawn, a lot or a roof and never on a walk. It keeps off every stop, find and the way of the test ride, and where it
## can it looks downhill, so there is more air.

const RAMPS := "res://data/ramps.json"
const BEFORE := 11.0
const AFTER := 14.0
const HALF := 1.25
const FREE := 0.55
## id, name, x, z, how far from there it may stand, how high, "roof" or "" or "lot"
const WANT := [
	["deck_roof", "The parking deck roof", -182.0, -212.0, 34.0, 0.85, "roof0"],
	["stadium_lot", "Beside the new stadium", -375.0, -190.0, 45.0, 1.0, "lot"],
	["harrison_lawn", "The top of the Harrison lawn", -225.0, -95.0, 45.0, 0.8, ""],
	["amphitheater", "The rim of the amphitheater", -40.0, -70.0, 34.0, 0.7, ""],
	["wilson_park", "Wilson Park", 300.0, 480.0, 60.0, 0.7, ""],
	["town_roof", "The roof downtown", 130.0, 680.0, 30.0, 0.8, "roof1"],
	["rice_lawn", "The north lawns", -330.0, -320.0, 60.0, 0.9, ""],
	["kilby_hill", "Below the science building", -320.0, 60.0, 70.0, 1.0, ""],
	["greek_row", "Behind Greek Row", -520.0, 250.0, 60.0, 0.9, ""],
	["ball_park", "Past the outfield", -600.0, -250.0, 70.0, 1.1, ""],
	["rogers_lawn", "The lawn at Rogers Hall", -30.0, 215.0, 50.0, 0.8, ""],
	["arts_lawn", "The arts corner", -120.0, 215.0, 60.0, 0.9, ""],
	["pope_lawn", "Up the hill from town", 200.0, 300.0, 70.0, 0.9, ""],
]
const MOST := 10

var _keep: Array[Vector3] = []       # x, z, meters to stay away from the wood
var _lines: Array[PackedVector2Array] = []
var _runs: Array[Vector3] = []       # x, height, z along the campus runs
var _close: Array[Vector3] = []      # those near the wish
const RUN_ROOM := 4.5
const DOOR := 9.0                    ## meters round the view of a hall, a base and the place before a door


func _work() -> void:
	for r: Dictionary in _stops:
		_keep.append(Vector3(r.x, r.z, 7.0))
	for f: Dictionary in _p.finds.rows:
		_keep.append(Vector3(_p.finds.at(f.id).x, _p.finds.at(f.id).y, 6.0))
	for p: Dictionary in _p.places():
		if p.has("x"):
			_keep.append(Vector3(p.x, p.z, 4.0))
	_keep.append(Vector3(_w.info.start.x, _w.info.start.z, 18.0))
	for g: Dictionary in _json(OUT).grinds if FileAccess.file_exists(OUT) else []:
		for q: Array in g.line:
			_keep.append(Vector3(q[0], q[2], 2.5))
	for leg: Dictionary in _json("res://tests/route.json").legs:
		var line := PackedVector2Array()
		for q: Array in leg.points:
			line.append(Vector2(q[0], q[1]))
		_lines.append(line)
	for j: Dictionary in _json("res://data/jumps.json").spots:
		if j.has("x"):
			var a := deg_to_rad(float(j.yaw_deg))
			for far: float in [0.0, 8.0]:
				_keep.append(Vector3(float(j.x) + sin(a) * far, float(j.z) + cos(a) * far, DOOR))
	for q: Vector2 in _p.whole.bases.spots:
		_keep.append(Vector3(q.x, q.y, DOOR))
	for l: Dictionary in _json("res://data/movein.json").lots:
		_keep.append(Vector3(l.x, l.z, DOOR))
	for r: Dictionary in _json("res://data/runs.json").runs:
		_along(r)
	var out: Array = []
	for want: Array in WANT:
		if out.size() >= MOST:
			break
		var t := Time.get_ticks_msec()
		var got := _look(want)
		print("  %-14s %s %d ms" % [want[0], got if not got.is_empty() else "NO PLACE", Time.get_ticks_msec() - t])
		if not got.is_empty():
			out.append(got)
	if OS.get_cmdline_user_args().has("dry"):
		return
	var text: PackedStringArray = []
	for r: Dictionary in out:
		text.append("\t\t" + JSON.stringify(r))
	var f := FileAccess.open(RAMPS, FileAccess.WRITE)
	f.store_string("{\n\t\"v\": 1,\n\t\"note\": \"The wooden ramps, by tools/map/bake_ramps.gd. x, z: the middle of the front edge. yaw_deg: the way it throws. long: front edge to lip. back: lip to back edge. high: of the lip. bend: 1 is straight. y: the ground there, which picks the floor on a roof.\",\n\t\"ramps\": [\n%s\n\t]\n}\n" % ",\n".join(text))
	f.close()
	print("  wrote ", RAMPS)


## The way of a run on the floor it is on, as tools/map/bake_runs.gd lays it.
func _along(r: Dictionary) -> void:
	var y: float = r.start[2]
	for k: int in range(1, (r.line as Array).size()):
		var a := Vector2(r.line[k - 1][0], r.line[k - 1][1])
		var b := Vector2(r.line[k][0], r.line[k][1])
		var steps := ceili(a.distance_to(b) / 0.5)
		for i: int in range(1, steps + 1):
			var q := a.lerp(b, float(i) / steps)
			y = _w.height_at(q, y)
			_runs.append(Vector3(q.x, y, q.y))


func _look(want: Array) -> Dictionary:
	var mid := Vector2(want[2], want[3])
	var far: float = want[4]
	var high: float = want[5]
	var kind: String = want[6]
	var roof: Object = _w.garages[int(kind.right(1))] if kind.begins_with("roof") else null
	var level := INF
	if roof:
		level = roof.floors[-1]
		mid = roof.to_world(Vector2(roof.long, roof.wide) * 0.5)
	var long := snappedf(1.9 + high * 0.75, 0.05)
	var back := snappedf(0.35 + high * 1.05, 0.05)
	_close = _runs.filter(func(q: Vector3) -> bool: return Vector2(q.x, q.z).distance_to(mid) < far + 12.0)
	var best := -INF
	var out := {}
	var n := int(far / 2.0)
	for j: int in range(-n, n + 1):
		for i: int in range(-n, n + 1):
			var foot := mid + Vector2(i, j) * 2.0
			if foot.distance_to(mid) > far or roof and not roof.holds(foot):
				continue
			var y0: float = level if roof else _w.ground(foot)
			if _w.collide(foot, 1.2, y0).z > 0.0 or not _wood_ok(foot, y0, kind):
				continue
			for k: int in 16:
				var yaw := TAU * k / 16.0
				if roof:                       # along the lines of the roof
					if k > 3:
						break
					var u: Vector2 = roof.turn([Vector2(1, 0), Vector2(0, 1), Vector2(-1, 0), Vector2(0, -1)][k])
					yaw = atan2(u.x, u.y)
				var s := _score(foot, yaw, y0, long, back, high, kind) - foot.distance_to(mid) * 0.02
				if s > best:
					best = s
					out = {"id": want[0], "name": want[1], "x": snappedf(foot.x, 0.01), "z": snappedf(foot.y, 0.01), "yaw_deg": snappedf(rad_to_deg(wrapf(yaw, -PI, PI)), 0.1),
						"high": high, "long": long, "back": back, "wide": 1.9, "bend": 1.7, "y": snappedf(y0, 0.01)}
	if not out.is_empty():
		print("  %-14s score %.2f" % [want[0], best])
	return out


func _h(p: Vector2, y: float) -> float:
	return _w.height_at(p, y)


func _wood_ok(p: Vector2, y: float, kind: String) -> bool:
	if kind.begins_with("roof"):
		return absf(_h(p, y) - y) < 0.02
	var on: int = _w.surface_at(p, y)
	return on == 0 or kind == "lot" and on == 2


func _score(foot: Vector2, yaw: float, y0: float, long: float, back: float, high: float, kind: String) -> float:
	var way := Vector2(sin(yaw), cos(yaw))
	var side := Vector2(way.y, -way.x)
	var whole := long + back
	var y1 := _h(foot + way * whole, y0)
	if absf(y1 - y0) > whole * 0.14:
		return -INF
	for q: Vector3 in _keep:
		if q.z > 0.0 and Vector2(q.x, q.y).distance_to(foot + way * whole * 0.5) < q.z + whole * 0.5:
			return -INF
	for line: PackedVector2Array in _lines:
		for i: int in range(1, line.size()):
			if Geometry2D.get_closest_point_to_segment(foot + way * whole * 0.5, line[i - 1], line[i]).distance_to(foot + way * whole * 0.5) < 4.5:
				return -INF
	for u: float in [0.0, 0.33, 0.66, 1.0]:       # the wood lies flat on the ground
		for v: float in [-0.95, 0.0, 0.95]:
			var p := foot + way * whole * u + side * v
			if absf(_h(p, y0) - lerpf(y0, y1, u)) > (0.02 if kind.begins_with("roof") else 0.11) or not _wood_ok(p, y0, kind):
				return -INF
	for k: int in [-8, -4, int(whole) + 4, int(whole) + 9]:      # a quick look saves most of the work
		if _w.collide(foot + way * k, FREE, y0).z > 0.0:
			return -INF
	var before := 9.0 if kind.begins_with("roof") else BEFORE
	var after := 11.0 if kind.begins_with("roof") else AFTER
	var y := y0
	for k: int in range(1, int(before) + 1):
		var h := _h(foot - way * k, y)
		if absf(h - y) > 0.16:
			return -INF
		y = h
		if not _free(foot - way * k, side, y):
			return -INF
	y = y1
	var end := foot + way * whole
	var land := y1
	for k: int in range(0, int(after) + 1):
		var h := _h(end + way * k, y)
		if h - y > 0.12 or y - h > 0.45:
			return -INF
		y = h
		if k == 5:
			land = h
		if not _free(end + way * k, side, y):
			return -INF
	var wood := foot + way * whole * 0.5
	for q: Vector3 in _close:
		if absf(q.y - y0) < 2.5 and Vector2(q.x, q.z).distance_to(wood) < RUN_ROOM:
			return -INF
	return clampf(y1 - land, -0.6, 1.6) * 2.0 + absf(y1 - y0) * -1.0


func _free(p: Vector2, side: Vector2, y: float) -> bool:
	for v: float in [-HALF, 0.0, HALF]:
		var q := p + side * v
		if _w.collide(q, FREE, y).z > 0.0 or _w.edge_dist(q) < 2.0 or _w.surface_at(q, y) in [4, 5, 6]:
			return false
	return true
