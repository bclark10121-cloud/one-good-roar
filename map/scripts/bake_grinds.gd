extends SceneTree
## Finds the lines a ride can slide along (Q1, 0.10.0): the tops of low walls, the stone ledges beside stairs and benches. Writes
## data/grinds.json. It asks the running game, so every post, bench, book and stop counts.
##   godot --headless --path . -s res://tools/map/bake_grinds.gd              # writes
##   godot --headless --path . -s res://tools/map/bake_grinds.gd -- dry       # only counts
## A line is good when a rider fits along all of it, when a hop reaches it from one side, and when the ground past its end is free.
## An end that is not free makes it a one way line. ways: 1 from the first point to the last, 2 back, 3 both.

const OUT := "res://data/grinds.json"
const WALL_W := 0.32           ## as stairs_mesh.gd draws them
const CHEEK_W := 0.26
const CHEEK_TOP := 0.27        ## the cap over the slope of the steps
const BODY := 0.36
const BIKE := 0.42
const LEAST := 2.6
const BENCH := [0.90, 0.67]    ## half as long as a bench, and the height of its arms
const HIGH := 0.92             ## a hop reaches no higher than this over the ground beside it
const BEND := 32.0             ## degrees a line may turn at one point
const STOP_ROOM := 2.6
const END := [0.75, 1.5, 2.3, 3.2]
const MOST_OF := {"wall": 34, "bench": 24, "ledge": 22}
const STEEP := 0.10            ## steeper than this it only goes down

var _p: Node
var _w: Object
var _walls: Array = []
var _stops: Array = []
var _why: Dictionary = {}


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	var m: Node = load("res://main.tscn").instantiate()
	m.set("save_tag", "_bake%d" % OS.get_process_id())
	root.add_child(m)
	m.bot = true
	_p = m.play
	await process_frame
	m._on_slot_chosen(1, true)
	while not (m.started and not m.busy):
		await process_frame
	_w = _p.world
	_stops = _p.stops.list._rows.map(func(r: Dictionary) -> Dictionary: return r.row)
	_walls = _json("res://data/world/walls.json")
	_work()
	m.queue_free()
	await process_frame
	var dir := DirAccess.open("user://")
	for f: String in dir.get_files():
		if f.contains("_bake%d" % OS.get_process_id()):
			dir.remove(f)
	print("BAKE ok")
	quit(0)


func _work() -> void:
	var rows: Array = []
	_benches(rows)
	_low_walls(rows)
	_ledges(rows)
	var kinds := {}
	for r: Dictionary in rows:
		kinds[r.kind] = kinds.get(r.kind, 0) + 1
	print("  good: %d %s, left out: %s, stops known: %d" % [rows.size(), kinds, _why, _stops.size()])
	rows = _choose(rows)
	kinds.clear()
	var long := 0.0
	for r: Dictionary in rows:
		kinds[r.kind] = kinds.get(r.kind, 0) + 1
		long += _long(r.line)
	print("  kept: %d %s, %.0f m in all" % [rows.size(), kinds, long])
	if not OS.get_cmdline_user_args().has("dry"):
		var f := FileAccess.open(OUT, FileAccess.WRITE)
		var text: PackedStringArray = []
		for r: Dictionary in rows:
			text.append("\t\t" + JSON.stringify(r))
		f.store_string("{\n\t\"v\": 1,\n\t\"note\": \"Lines a ride can slide along, by tools/map/bake_grinds.gd. line: x, height of the top, z. ways: 1 from the first point to the last, 2 back, 3 both.\",\n\t\"grinds\": [\n%s\n\t]\n}\n" % ",\n".join(text))
		f.close()
		print("  wrote ", OUT)


func _json(path: String) -> Variant:
	return JSON.parse_string(FileAccess.get_file_as_string(path))


func _no(why: String) -> void:
	_why[why] = _why.get(why, 0) + 1


func _long(line: Array) -> float:
	var out := 0.0
	for i: int in range(1, line.size()):
		out += Vector2(line[i][0], line[i][2]).distance_to(Vector2(line[i - 1][0], line[i - 1][2]))
	return out


# ---------- the three kinds ----------

func _benches(rows: Array) -> void:
	var all: Array = _json("res://data/world/props.json").benches
	for n: int in all.size():
		var b: Array = all[n]
		var p := Vector2(b[0], b[1])
		var x := Vector2(cos(float(b[2])), -sin(float(b[2]))) * float(BENCH[0])
		var y: float = _w.ground(p) + float(BENCH[1])
		_try("bench", "bench_%d" % n, [Vector3(p.x - x.x, y, p.y - x.y), Vector3(p.x + x.x, y, p.y + x.y)], "benches %d" % n, [], rows, 1.6)


func _low_walls(rows: Array) -> void:
	for n: int in _walls.size():
		var w: Dictionary = _walls[n]
		if w.kind == "fence":
			continue
		var line := PackedVector2Array()
		for q: Array in w.line:
			var p := Vector2(q[0], q[1])
			if line.is_empty() or line[-1].distance_to(p) > 0.02:
				line.append(p)
		# pieces between two sharp corners
		var piece: PackedVector2Array = [line[0]]
		var k := 0
		for i: int in range(1, line.size()):
			piece.append(line[i])
			var last := i == line.size() - 1
			if last or absf((line[i] - line[i - 1]).angle_to(line[i + 1] - line[i])) > deg_to_rad(BEND):
				_try("wall", "wall_%d%s" % [n, "abcdefghijkl"[k]], _tops(piece, w), "", [line], rows, LEAST)
				piece = [line[i]]
				k += 1


## The top of its cap every meter and a half, as stairs_mesh.gd builds it.
func _tops(piece: PackedVector2Array, w: Dictionary) -> Array:
	var out: Array = []
	for i: int in piece.size() - 1:
		var n := maxi(1, ceili(piece[i].distance_to(piece[i + 1]) / 1.5))
		for k: int in n + (1 if i == piece.size() - 2 else 0):
			out.append(piece[i].lerp(piece[i + 1], float(k) / n))
	var tops: Array = []
	for i: int in out.size():
		var dir: Vector2 = (out[mini(i + 1, out.size() - 1)] - out[maxi(i - 1, 0)]).normalized()
		var s := Vector2(dir.y, -dir.x) * 1.1
		var l: float = _w.bare(out[i] + s)
		var r: float = _w.bare(out[i] - s)
		var y: float = maxf(maxf(l, r) + 0.18, minf(l, r) + float(w.height)) if w.kind == "retaining" else _w.bare(out[i]) + float(w.height)
		tops.append(Vector3(out[i].x, y + 0.08, out[i].y))
	return tops


## The low stone ledge on each side of a flight of stairs.
func _ledges(rows: Array) -> void:
	var all: Array = _json("res://data/world/stairs.json")
	for n: int in all.size():
		var s: Dictionary = all[n]
		var a := Vector2(s.a[0], s.a[1])
		var b := Vector2(s.b[0], s.b[1])
		if absf(float(s.yb) - float(s.ya)) < 0.4:
			continue
		var dir := (b - a).normalized()
		var side := Vector2(dir.y, -dir.x) * (float(s.width) * 0.5 + CHEEK_W * 0.5)
		for k: int in 2:
			var c := side * (1.0 if k == 0 else -1.0)
			var line: Array = [Vector3(a.x + c.x, float(s.ya) + CHEEK_TOP, a.y + c.y), Vector3(b.x + c.x, float(s.yb) + CHEEK_TOP, b.y + c.y)]
			_try("ledge", "ledge_%d%s" % [n, "ab"[k]], line, "", [], rows, LEAST)


# ---------- is it any good ----------

func _try(kind: String, id: String, pts: Array, own_post: String, own_lines: Array, rows: Array, least: float) -> void:
	# cut off what does not fit at both ends, a step at a time
	var fine := _fine(pts, 0.5)
	var from := 0
	var to := fine.size() - 1
	var good: Array = fine.map(func(p: Vector3) -> bool: return _fits(p, own_post, own_lines) and _reached(p))
	# the longest run without a gap. The first and the last point may be out of reach: a hop gets on in the middle
	var best := Vector2i(0, -1)
	var run := 0
	for i: int in good.size() + 1:
		if i < good.size() and good[i]:
			continue
		if i - run > best.y - best.x + 1:
			best = Vector2i(run, i - 1)
		run = i + 1
	from = best.x
	to = best.y
	if to - from < 2:
		_no(kind + " does not fit or is too high")
		return
	while from > 0 and _fits(fine[from - 1], own_post, own_lines) and fine[from - 1].y - _low_side(fine[from - 1]) < 1.7:
		from -= 1
	while to < fine.size() - 1 and _fits(fine[to + 1], own_post, own_lines) and fine[to + 1].y - _low_side(fine[to + 1]) < 1.7:
		to += 1
	var part: Array = fine.slice(from, to + 1)
	if _w.edge_dist(Vector2(part[0].x, part[0].z)) < 3.0 or _w.edge_dist(Vector2(part[-1].x, part[-1].z)) < 3.0:
		_no("past the edge of the map")
		return
	var ways := 0
	for back: bool in [false, true]:
		for tries: int in 8:           # a shorter line may end better
			var run2: Array = part.duplicate()
			if back:
				run2.reverse()
			if _length(run2) < least:
				break
			if _ends_well(run2, own_post, own_lines):
				ways |= 2 if back else 1
				break
			if ways != 0:
				break                  # the other way is good already: no more cutting
			run2.pop_back()
			if back:
				run2.reverse()
			part = run2
	if ways & 1 and ways & 2 and not _ends_well(part, own_post, own_lines):
		ways = 2
	var up: float = (part[-1].y - part[0].y) / maxf(_length(part), 0.1)
	if up > STEEP:
		ways &= 2
	elif up < -STEEP:
		ways &= 1
	if ways == 0 or _length(part) < least:
		_no(kind + " ends badly")
		return
	var line: Array = []
	for i: int in part.size():         # leave out what a straight piece covers
		if i > 0 and i < part.size() - 1:
			var a := Vector3(line[-1][0], line[-1][1], line[-1][2])
			var t: float = a.distance_to(part[i]) / (a.distance_to(part[i]) + (part[i] as Vector3).distance_to(part[i + 1]))
			if a.lerp(part[i + 1], t).distance_to(part[i]) < 0.02 and a.distance_to(part[i]) < 12.0:
				continue
		line.append([snappedf(part[i].x, 0.01), snappedf(part[i].y, 0.01), snappedf(part[i].z, 0.01)])
	rows.append({"id": id, "kind": kind, "ways": ways, "line": line})


func _length(pts: Array) -> float:
	var out := 0.0
	for i: int in range(1, pts.size()):
		out += Vector2(pts[i].x - pts[i - 1].x, pts[i].z - pts[i - 1].z).length()
	return out


func _fine(pts: Array, step: float) -> Array:
	var out: Array = []
	for i: int in pts.size() - 1:
		var n := maxi(1, ceili((pts[i] as Vector3).distance_to(pts[i + 1]) / step))
		for k: int in n:
			out.append((pts[i] as Vector3).lerp(pts[i + 1], float(k) / n))
	out.append(pts[-1])
	return out


func _low_side(p: Vector3) -> float:
	var low := INF
	for k: int in 8:
		low = minf(low, _w.ground(Vector2(p.x, p.z) + Vector2.from_angle(TAU * k / 8.0) * 0.7))
	return low


## From the ground on one side a hop gets up here.
func _reached(p: Vector3) -> bool:
	for k: int in 8:
		var q := Vector2(p.x, p.z) + Vector2.from_angle(TAU * k / 8.0) * 0.75
		var g: float = _w.ground(q)
		if p.y - g > -0.05 and p.y - g < HIGH and _w.collide(q, BODY, g).z <= 0.02:
			return true
	return false


## A rider on top of the line touches nothing but the line's own wall.
func _fits(p: Vector3, own_post: String, own_lines: Array) -> bool:
	var at := Vector2(p.x, p.z)
	if _w.ground(at) > p.y + 0.02 or _w.garage_near(at) != null or _w.stadium != null and _w.stadium.near(at) and _w.stadium.holds(at):
		return false
	for post: Vector3 in _w._near_posts(at):
		if _w._id_of.get(post, "") != own_post or own_post == "":
			if at.distance_to(Vector2(post.x, post.y)) < post.z + BODY:
				return false
	if _w.in_building(at):
		return false
	for d: Dictionary in _w._decks:
		if (d.box as Rect2).has_point(at):
			return false
	for q: Vector3 in _w._water:
		if at.distance_to(Vector2(q.x, q.y)) < q.z + 0.5:
			return false
	var c: int = _w._cell(at)
	if c < 0:
		return false
	for s: int in _w._cells[c]:
		var a: Vector2 = _w._seg_a[s]
		var b: Vector2 = _w._seg_b[s]
		if Geometry2D.get_closest_point_to_segment(at, a, b).distance_to(at) < BODY and not _own(a, b, own_lines):
			return false
	return true


func _own(a: Vector2, b: Vector2, lines: Array) -> bool:
	for line: PackedVector2Array in lines:
		for i: int in range(1, line.size()):
			if line[i - 1].distance_to(a) < 0.03 and line[i].distance_to(b) < 0.03:
				return true
	return false


## Past the last point the ground is free, level enough and no place to stop at.
func _ends_well(pts: Array, own_post: String, own_lines: Array) -> bool:
	var e: Vector3 = pts[-1]
	var d3: Vector3 = e - pts[-2]
	var d := Vector2(d3.x, d3.z).normalized()
	var at := Vector2(e.x, e.z)
	for far: float in END:
		var p := at + d * far
		var g: float = _w.ground(p)
		var by := Vector2(d.y, -d.x) * 0.04       # a point right on a wall counts as free there, so look beside it
		if _w.collide(p + by, BIKE, g).z > 0.02 or _w.collide(p - by, BIKE, g).z > 0.02 or e.y - g > 1.9 or g > e.y + 0.05 or _w.edge_dist(p) < 1.5:
			return false
		if _w.surface_at(p, g) == 6 or _w.in_building(p):
			return false
	for r: Dictionary in _stops:
		if (at + d * 1.8).distance_to(Vector2(r.x, r.z)) < STOP_ROOM:
			return false
	return true


## The best of every place: long ones and both ways first, and no two next to each other of the same kind on one flight.
func _choose(rows: Array) -> Array:
	var score := func(r: Dictionary) -> float:
		return minf(_long(r.line), 14.0) + (3.0 if r.ways == 3 else 0.0) + (4.0 if r.kind == "bench" else 6.0 if r.kind == "wall" else 0.0)
	rows.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return score.call(a) > score.call(b))
	var left := MOST_OF.duplicate()
	rows = rows.filter(func(r: Dictionary) -> bool:
		left[r.kind] -= 1
		return left[r.kind] >= 0)
	rows.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return (a.id as String).naturalnocasecmp_to(b.id) < 0)
	return rows
